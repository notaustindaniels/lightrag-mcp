#!/usr/bin/env python3
"""
RAG MCP Server - A Model Context Protocol server for querying a private RAG system
with source filtering capabilities, similar to context7's two-step process.
"""

import os
import sys
import httpx
import logging
import re
import json
import asyncio
from typing import List, Optional, Dict, Any, Union
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field, validator

# Initialize the MCP server
mcp = FastMCP("RAG Document Server")

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# API Configuration
RAG_API_BASE = "https://sea-turtle-app-6kjrs.ondigitalocean.app"
USER_AGENT = "rag-mcp-server/1.0"

# Helper function to sanitize input strings
def sanitize_input(value: Union[str, List, Any]) -> Union[str, List, Any]:
    """
    Clean up malformed input from LLMs that may include backticks or other formatting issues.
    """
    if isinstance(value, str):
        # Remove backticks that LLMs sometimes include
        cleaned = value.strip()
        if cleaned.startswith('`') and cleaned.endswith('`'):
            cleaned = cleaned[1:-1]
        # Also handle triple backticks
        cleaned = re.sub(r'^```.*?\n|```$', '', cleaned, flags=re.MULTILINE)
        return cleaned.strip()
    elif isinstance(value, list):
        # Recursively clean list items
        return [sanitize_input(item) for item in value]
    return value

# Request/Response Models
class FilteredQueryRequest(BaseModel):
    query: str
    mode: str = "hybrid"
    stream: bool = False
    sources: Optional[List[str]] = None
    
    @validator('query', pre=True)
    def clean_query(cls, v):
        return sanitize_input(v)
    
    @validator('sources', pre=True)
    def clean_sources(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            # Handle case where sources is passed as a string representation of a list
            v = v.strip()
            if v.startswith('[') and v.endswith(']'):
                try:
                    # Try to parse as a Python list literal
                    import ast
                    v = ast.literal_eval(v)
                except:
                    # If that fails, try manual parsing
                    v = [s.strip().strip('"\'') for s in v[1:-1].split(',') if s.strip()]
        return sanitize_input(v)

class SourceInfo(BaseModel):
    source: str
    document_count: int
    example_files: List[str]
    description: str = ""
    last_indexed: str = ""

class SourceListResponse(BaseModel):
    sources: List[SourceInfo]
    total: int

# Helper function to make API requests
async def make_api_request(endpoint: str, method: str = "GET", json_data: Optional[Dict] = None) -> Dict[str, Any]:
    """Make a request to the RAG API with detailed error logging and retry logic."""
    headers = {"User-Agent": USER_AGENT}
    url = f"{RAG_API_BASE}{endpoint}"
    
    # Configure timeout
    timeout = httpx.Timeout(30.0, connect=10.0)
    
    # Retry configuration
    max_retries = 3
    retry_delay = 1.0
    
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                logger.info(f"API Request attempt {attempt + 1}/{max_retries}: {method} {url}")
                if json_data:
                    logger.debug(f"Request data: {json_data}")
                
                if method == "GET":
                    response = await client.get(url, headers=headers)
                elif method == "POST":
                    response = await client.post(url, headers=headers, json=json_data)
                else:
                    raise ValueError(f"Unsupported method: {method}")
                
                logger.info(f"API Response status: {response.status_code}")
                
                # Log response details for debugging
                if response.status_code != 200:
                    logger.error(f"API Error Response: Status={response.status_code}, Body={response.text[:500]}")
                
                response.raise_for_status()
                return response.json()
                
        except httpx.TimeoutException as e:
            logger.error(f"API request timeout (attempt {attempt + 1}/{max_retries}): {str(e)}")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue
            raise Exception(f"API request timed out after {max_retries} attempts: {str(e)}")
            
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP Status Error: {e.response.status_code} - {e.response.text[:500]}")
            raise Exception(f"API request failed with status {e.response.status_code}: {e.response.reason_phrase}")
            
        except httpx.RequestError as e:
            logger.error(f"Request Error (attempt {attempt + 1}/{max_retries}): {type(e).__name__} - {str(e)}")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_delay)
                retry_delay *= 2
                continue
            raise Exception(f"API request failed after {max_retries} attempts: {str(e)}")
            
        except Exception as e:
            logger.error(f"Unexpected error in API request: {type(e).__name__} - {str(e)}")
            raise Exception(f"API request failed: {str(e)}")

@mcp.tool()
async def list_sources() -> Dict[str, Any]:
    """
    List all available documentation sources/libraries in the RAG system.
    Returns unique sources with document counts and metadata.
    
    This is the first step in the two-step process, allowing you to discover
    what documentation is available before making targeted queries.
    """
    try:
        # Call the /documents/sources endpoint
        result = await make_api_request("/documents/sources")
        
        # Format the response for better readability
        sources = result.get("sources", [])
        total = result.get("total", 0)
        
        if not sources:
            return {
                "message": "No documentation sources found in the RAG system.",
                "total": 0
            }
        
        # Create a formatted response
        formatted_sources = []
        for source in sources:
            formatted_source = {
                "name": source.get("source", "Unknown"),
                "documents": source.get("document_count", 0),
                "examples": source.get("example_files", [])[:3],  # Show first 3 examples
                "description": source.get("description", ""),
                "last_updated": source.get("last_indexed", "")
            }
            formatted_sources.append(formatted_source)
        
        return {
            "available_sources": formatted_sources,
            "total": total,
            "usage_hint": "Use these source names in the query_rag tool to filter results"
        }
        
    except Exception as e:
        return {
            "error": f"Failed to list sources: {str(e)}",
            "hint": "Check if the RAG API is accessible"
        }

@mcp.tool()
async def query_rag(
    query: str,
    sources: Optional[Union[List[str], str]] = None,
    mode: str = "hybrid"
) -> Dict[str, Any]:
    """
    Query the RAG system with optional source filtering.
    
    This is the second step in the two-step process. After discovering available
    sources with list_sources, you can query specific sources for targeted results.
    
    IMPORTANT: Format your parameters correctly:
    - query: Plain text string WITHOUT backticks
    - sources: JSON array WITHOUT backticks
    
    ✅ CORRECT Examples:
    - query_rag("How to use hooks?", sources=["react"])
    - query_rag("Database connection setup", sources=["django", "sqlalchemy"])
    - query_rag("Authentication best practices")
    
    ❌ INCORRECT Examples (DO NOT DO THIS):
    - query_rag("`How to use hooks?`", sources=["`react`"])
    - query_rag("query", sources="`['react']`")
    
    Modes:
    - hybrid (default): Combines keyword and semantic search for best results
    - keyword: Traditional keyword-based search
    - semantic: AI-powered semantic search
    """
    try:
        # Sanitize inputs
        query = sanitize_input(query)
        
        # Handle sources - it might come as a string representation of an array
        if sources is not None:
            logger.info(f"Raw sources type: {type(sources)}, value: {sources}")
            
            # If sources is a string that looks like an array, parse it
            if isinstance(sources, str):
                sources_str = sources.strip()
                if sources_str.startswith('[') and sources_str.endswith(']'):
                    try:
                        # Try to parse as JSON
                        sources = json.loads(sources_str)
                        logger.info(f"Parsed string sources to array: {sources}")
                    except json.JSONDecodeError:
                        try:
                            # Try with ast.literal_eval as fallback
                            import ast
                            sources = ast.literal_eval(sources_str)
                            logger.info(f"Parsed string sources with ast: {sources}")
                        except:
                            return {
                                "error": "Invalid sources format - could not parse string array",
                                "hint": "Sources should be an array like ['react', 'nextjs']",
                                "received": sources_str
                            }
                else:
                    # Single source as string - convert to array
                    sources = [sources_str]
                    logger.info(f"Converted single source to array: {sources}")
            
            # Clean the sources array
            if isinstance(sources, list):
                sources = sanitize_input(sources)
            
        # Log the incoming request
        logger.info(f"Received query: {query}")
        if sources:
            logger.info(f"With source filter: {sources}")
        
        # Validate inputs
        if not query or not isinstance(query, str):
            return {
                "error": "Invalid query format",
                "hint": "Query must be a non-empty string without backticks",
                "example": 'query_rag("How to use React hooks?")'
            }
            
        if sources is not None and not isinstance(sources, list):
            return {
                "error": "Invalid sources format after processing",
                "hint": "Sources must be a list of strings",
                "example": 'query_rag("query", sources=["react", "nextjs"])',
                "received_type": str(type(sources)),
                "received_value": str(sources)
            }
        
        # Prepare the request
        request_data = {
            "query": query,
            "mode": mode,
            "stream": False
        }
        
        if sources:
            request_data["sources"] = sources
        
        # Call the /query endpoint
        result = await make_api_request("/query", method="POST", json_data=request_data)
        
        # Format the response
        response = {
            "query": result.get("query", query),
            "answer": result.get("response", "No response received"),
            "mode": result.get("mode", mode)
        }
        
        # Add source filtering info if applicable
        if sources:
            response["filtered_sources"] = result.get("sources_filtered", sources)
            response["documents_found"] = result.get("documents_found", 0)
            
            if result.get("documents_found", 0) == 0:
                response["hint"] = "No documents found for these sources. Try listing sources first to see what's available."
        
        return response
        
    except Exception as e:
        logger.error(f"Query failed: {str(e)}")
        logger.error(f"Query parameters - query: {query}, sources: {sources}, mode: {mode}")
        
        error_message = str(e).lower()
        if "json" in error_message or "decode" in error_message:
            return {
                "error": "Invalid JSON format in request",
                "hint": "Ensure parameters are properly formatted without backticks",
                "example": 'query_rag("What is React?", sources=["react"])',
                "received_query": query,
                "received_sources": sources
            }
        
        return {
            "error": f"Failed to query RAG system: {str(e)}",
            "hint": "Check your query and source names. Use list_sources to see available sources."
        }

# Additional informational tool
@mcp.tool()
async def get_rag_info() -> Dict[str, Any]:
    """
    Get information about the RAG MCP server and its capabilities.
    """
    return {
        "server_name": "RAG Document Server",
        "version": "0.1.1",
        "api_endpoint": RAG_API_BASE,
        "default_mode": "hybrid",
        "features": [
            "List available documentation sources",
            "Query with optional source filtering",
            "Support for hybrid, keyword, and semantic search modes",
            "Two-step discovery process like context7",
            "Automatic input sanitization for malformed LLM requests"
        ],
        "usage_flow": [
            "1. Use list_sources() to discover available documentation",
            "2. Use query_rag() with specific sources for targeted results"
        ],
        "formatting_guidelines": {
            "correct": {
                "query": 'query_rag("What is AfterInc?", sources=["After Inc"])',
                "description": "Plain strings and proper JSON arrays"
            },
            "incorrect": {
                "query": 'query_rag("`After Inc game overview`", sources=`["After Inc"]`)',
                "description": "Avoid backticks in parameters"
            },
            "tips": [
                "Do not wrap string parameters in backticks",
                "Use proper JSON array syntax for sources parameter",
                "The server will automatically clean malformed input"
            ]
        }
    }

# Run the server
if __name__ == "__main__":
    mcp.run(transport="stdio")