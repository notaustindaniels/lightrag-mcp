#!/usr/bin/env python3
"""Test script to simulate MCP requests with malformed JSON"""

import json
import subprocess
import sys

# Test the preprocessing function directly
sys.path.insert(0, '/Users/austin/mcp_server')
from rag_mcp_server_wrapped import preprocess_json_line

# Test case: Exact format from LLM
test_json = '{ `query`: `game mechanics core functionality systems`, `sources`: `[\\"After Inc\\"]` }'

print("Testing preprocessing function:")
print(f"Input:  {test_json}")
processed = preprocess_json_line(test_json)
print(f"Output: {processed}")

# Validate the output
try:
    parsed = json.loads(processed)
    print("✓ Valid JSON!")
    print(f"Parsed query: {parsed.get('query')}")
    print(f"Parsed sources: {parsed.get('sources')}")
except Exception as e:
    print(f"✗ Invalid JSON: {e}")

# Now let's create a proper MCP request structure
print("\n" + "="*50)
print("Creating MCP request structure:")

# This is what the MCP protocol expects
mcp_request = {
    "jsonrpc": "2.0",
    "id": "test-1",
    "method": "tools/call",
    "params": {
        "name": "query_rag",
        "arguments": {
            "query": "game mechanics core functionality systems",
            "sources": ["After Inc"]
        }
    }
}

print(json.dumps(mcp_request, indent=2))