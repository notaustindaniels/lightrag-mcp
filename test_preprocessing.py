#!/usr/bin/env python3
"""Test script to verify JSON preprocessing"""

import sys
sys.path.insert(0, '/Users/austin/mcp_server')

from rag_mcp_server_wrapped import preprocess_json_line

# Test cases
test_cases = [
    # Case 1: EXACT format from LLM - backticks as JSON delimiters
    {
        "input": '{ `query`: `game mechanics overview systems resources`, `sources`: `[\\"After Inc\\"]` }',
        "expected": '{ "query": "game mechanics overview systems resources", "sources": ["After Inc"] }'
    },
    # Case 2: Backticks with escaped quotes in array (old format)
    {
        "input": '{"query": "`game mechanics overview`", "sources": "`[\\"After Inc\\"]`"}',
        "expected": '{"query": "game mechanics overview", "sources": ["After Inc"]}'
    },
    # Case 3: Simple backticks as delimiters
    {
        "input": '{ `query`: `What is React?`, `mode`: `hybrid` }',
        "expected": '{ "query": "What is React?", "mode": "hybrid" }'
    },
    # Case 4: Complex array with backticks as delimiters
    {
        "input": '{ `sources`: `[\\"react\\", \\"nextjs\\"]` }',
        "expected": '{ "sources": ["react", "nextjs"] }'
    },
    # Case 5: Already valid JSON (should not change much)
    {
        "input": '{"query": "What is React?", "sources": ["react"]}',
        "expected": '{"query": "What is React?", "sources": ["react"]}'
    },
    # Case 6: Mixed - some backticks as delimiters, some in values
    {
        "input": '{ `query`: `test query`, "sources": ["valid"], `mode`: `hybrid` }',
        "expected": '{ "query": "test query", "sources": ["valid"], "mode": "hybrid" }'
    }
]

print("Testing JSON preprocessing...")
print("-" * 50)

for i, test in enumerate(test_cases, 1):
    print(f"\nTest {i}:")
    print(f"Input:    {test['input']}")
    
    result = preprocess_json_line(test['input'])
    print(f"Output:   {result.strip()}")
    print(f"Expected: {test['expected']}")
    
    # Try to parse the result as JSON
    try:
        import json
        json.loads(result)
        print("✓ Valid JSON")
    except Exception as e:
        print(f"✗ Invalid JSON: {e}")
    
    print("-" * 30)