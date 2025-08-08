#!/usr/bin/env python3
"""Test the string sources parsing"""

import asyncio
import sys
sys.path.insert(0, '/Users/austin/mcp_server')

from rag_mcp_server import query_rag

async def test_string_sources():
    print("Testing string sources parsing...")
    
    # Test 1: String array (like MCP sends)
    print("\nTest 1: String representation of array")
    result = await query_rag(
        query="Test query",
        sources='["After Inc"]'  # This is how MCP sends it
    )
    print(f"Result: {result}")
    
    # Test 2: Normal array
    print("\nTest 2: Normal array")
    result = await query_rag(
        query="Test query",
        sources=["After Inc"]
    )
    print(f"Result: {result}")
    
    # Test 3: String array with escaped quotes
    print("\nTest 3: String with escaped quotes")
    result = await query_rag(
        query="Test query",
        sources='[\\"After Inc\\"]'
    )
    print(f"Result: {result}")

# Run the test
asyncio.run(test_string_sources())