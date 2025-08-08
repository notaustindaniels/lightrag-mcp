#!/usr/bin/env python3
"""
RAG MCP Server with custom stdio handling to fix malformed JSON from LLMs
"""

import sys
import re
import json
import asyncio
import os
from datetime import datetime
from io import TextIOWrapper
from contextlib import asynccontextmanager

import anyio
import anyio.lowlevel
from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

import mcp.types as types
from mcp.shared.message import SessionMessage

# Import our main server
from rag_mcp_server import mcp, logger

# Set up file logging
DEBUG_DIR = "/Users/austin/mcp_server/debug_logs"
os.makedirs(DEBUG_DIR, exist_ok=True)

# Log file paths
STARTUP_LOG = os.path.join(DEBUG_DIR, "server_startup.log")
REQUEST_LOG = os.path.join(DEBUG_DIR, "requests.log")
ERROR_LOG = os.path.join(DEBUG_DIR, "errors.log")

def log_to_file(filepath, message):
    """Write a timestamped message to a log file"""
    timestamp = datetime.now().isoformat()
    with open(filepath, 'a') as f:
        f.write(f"[{timestamp}] {message}\n")
        f.flush()

# Log server startup
log_to_file(STARTUP_LOG, "=== RAG MCP Server Wrapped Starting ===")
log_to_file(STARTUP_LOG, f"Python version: {sys.version}")
log_to_file(STARTUP_LOG, f"Working directory: {os.getcwd()}")
log_to_file(STARTUP_LOG, "Server initialized with JSON preprocessing enabled")


def preprocess_json_line(line: str) -> str:
    """
    Preprocess a JSON line to fix common formatting issues from LLMs.
    
    Issues fixed:
    1. Backticks used as JSON delimiters: `key`: `value` -> "key": "value"
    2. Escaped quotes in values: [\"item\"] -> ["item"]
    3. Complete malformed JSON structure with backticks
    """
    try:
        # Log the raw input
        logger.info(f"Raw JSON input: {line.strip()}")
        log_to_file(REQUEST_LOG, f"RAW: {line.strip()}")
        
        # Save raw input to debug file
        request_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        raw_file = os.path.join(DEBUG_DIR, f"raw_{request_id}.json")
        with open(raw_file, 'w') as f:
            f.write(line)
        
        # The LLM is sending JSON with backticks as delimiters:
        # { `query`: `value`, `sources`: `[\"After Inc\"]` }
        # We need to convert this to valid JSON
        
        # First, let's handle the specific pattern where backticks are used as JSON delimiters
        # Pattern: `key`: `value` -> "key": "value"
        # But we need to be careful with values that contain escaped quotes
        
        def replace_backtick_pair(match):
            # Group 1: optional whitespace before first backtick
            # Group 2: content between first backticks (key)
            # Group 3: optional whitespace and colon
            # Group 4: optional whitespace after colon
            # Group 5: content between second backticks (value)
            
            key = match.group(2)
            value = match.group(5)
            
            # Process the value
            # First, unescape quotes
            value_unescaped = value.replace('\\"', '"')
            
            # Check if the value is a JSON array or object
            value_stripped = value_unescaped.strip()
            if (value_stripped.startswith('[') and value_stripped.endswith(']')) or \
               (value_stripped.startswith('{') and value_stripped.endswith('}')):
                try:
                    # Validate it's proper JSON
                    json.loads(value_stripped)
                    # Return without quotes around the value
                    return f'"{key}": {value_stripped}'
                except Exception as e:
                    log_to_file(ERROR_LOG, f"Failed to parse array/object value: {e}")
                    # If it fails, treat as string
                    pass
            
            # For string values, keep them quoted
            # But escape any unescaped quotes
            value_escaped = value_unescaped.replace('"', '\\"')
            return f'"{key}": "{value_escaped}"'
        
        # Pattern to match: `key`: `value`
        # This handles the backtick delimiter case
        pattern = r'(\s*)`([^`]+)`(\s*:\s*)(`([^`]+)`)'
        processed = re.sub(pattern, replace_backtick_pair, line)
        
        # If no backtick pairs were found, fall back to simple replacement
        # This handles the edge case where backticks might be used differently
        if processed == line:
            # Simple replacement of all backticks
            processed = line.replace('`', '"')
            
            # Fix any resulting double quotes
            processed = processed.replace('""', '"')
        
        # Log the processed output
        logger.info(f"Processed JSON: {processed.strip()}")
        log_to_file(REQUEST_LOG, f"PROCESSED: {processed.strip()}")
        
        # Save processed output to debug file
        processed_file = os.path.join(DEBUG_DIR, f"processed_{request_id}.json")
        with open(processed_file, 'w') as f:
            f.write(processed)
        
        # Validate the processed JSON
        try:
            json.loads(processed)
            log_to_file(REQUEST_LOG, f"VALID: JSON validation successful")
        except Exception as e:
            log_to_file(ERROR_LOG, f"Processed JSON is invalid: {e}")
            log_to_file(ERROR_LOG, f"Processed content: {processed}")
        
        return processed
        
    except Exception as e:
        error_msg = f"Error in preprocess_json_line: {str(e)}"
        logger.error(error_msg)
        log_to_file(ERROR_LOG, error_msg)
        log_to_file(ERROR_LOG, f"Input that caused error: {line}")
        # Return original line if preprocessing fails
        return line


@asynccontextmanager
async def custom_stdio_server(
    stdin: anyio.AsyncFile[str] | None = None,
    stdout: anyio.AsyncFile[str] | None = None,
):
    """
    Custom stdio server that preprocesses input to fix malformed JSON.
    """
    # Set up stdin/stdout with UTF-8 encoding
    if not stdin:
        stdin = anyio.wrap_file(TextIOWrapper(sys.stdin.buffer, encoding="utf-8"))
    if not stdout:
        stdout = anyio.wrap_file(TextIOWrapper(sys.stdout.buffer, encoding="utf-8"))

    read_stream: MemoryObjectReceiveStream[SessionMessage | Exception]
    read_stream_writer: MemoryObjectSendStream[SessionMessage | Exception]

    write_stream: MemoryObjectSendStream[SessionMessage]
    write_stream_reader: MemoryObjectReceiveStream[SessionMessage]

    read_stream_writer, read_stream = anyio.create_memory_object_stream(0)
    write_stream, write_stream_reader = anyio.create_memory_object_stream(0)

    async def stdin_reader():
        log_to_file(STARTUP_LOG, "stdin_reader started")
        try:
            async with read_stream_writer:
                log_to_file(STARTUP_LOG, "Waiting for input from stdin...")
                async for line in stdin:
                    log_to_file(REQUEST_LOG, f"=== New request received ===")
                    try:
                        # Preprocess the line to fix malformed JSON
                        processed_line = preprocess_json_line(line)
                        
                        # Try to parse the processed JSON
                        message = types.JSONRPCMessage.model_validate_json(processed_line)
                        log_to_file(REQUEST_LOG, f"Successfully parsed message: {message.method if hasattr(message, 'method') else 'response'}")
                    except Exception as exc:
                        error_msg = f"Failed to parse JSON: {exc}"
                        logger.error(error_msg)
                        logger.error(f"Original line: {line}")
                        logger.error(f"Processed line: {processed_line}")
                        log_to_file(ERROR_LOG, error_msg)
                        log_to_file(ERROR_LOG, f"Original: {line}")
                        log_to_file(ERROR_LOG, f"Processed: {processed_line}")
                        await read_stream_writer.send(exc)
                        continue

                    session_message = SessionMessage(message)
                    await read_stream_writer.send(session_message)
                    log_to_file(REQUEST_LOG, "Message sent to MCP server")
        except anyio.ClosedResourceError:
            log_to_file(STARTUP_LOG, "stdin_reader closed")
            await anyio.lowlevel.checkpoint()
        except Exception as e:
            log_to_file(ERROR_LOG, f"Unexpected error in stdin_reader: {e}")
            raise

    async def stdout_writer():
        try:
            async with write_stream_reader:
                async for session_message in write_stream_reader:
                    json_str = session_message.message.model_dump_json(by_alias=True, exclude_none=True)
                    await stdout.write(json_str + "\n")
                    await stdout.flush()
        except anyio.ClosedResourceError:
            await anyio.lowlevel.checkpoint()

    async with anyio.create_task_group() as tg:
        tg.start_soon(stdin_reader)
        tg.start_soon(stdout_writer)
        yield read_stream, write_stream


async def run_server_with_custom_stdio():
    """Run the MCP server with custom stdio handling."""
    log_to_file(STARTUP_LOG, "run_server_with_custom_stdio called")
    try:
        async with custom_stdio_server() as (read_stream, write_stream):
            log_to_file(STARTUP_LOG, "Custom stdio server created, starting MCP server...")
            await mcp._mcp_server.run(
                read_stream,
                write_stream,
                mcp._mcp_server.create_initialization_options(),
            )
    except Exception as e:
        error_msg = f"Error in run_server_with_custom_stdio: {e}"
        log_to_file(ERROR_LOG, error_msg)
        logger.error(error_msg)
        raise


if __name__ == "__main__":
    log_to_file(STARTUP_LOG, "Main entry point reached")
    try:
        # Run the server with our custom stdio handler
        anyio.run(run_server_with_custom_stdio)
    except KeyboardInterrupt:
        log_to_file(STARTUP_LOG, "Server stopped by user (KeyboardInterrupt)")
    except Exception as e:
        log_to_file(ERROR_LOG, f"Server crashed with error: {e}")
        raise