# RAG MCP Server

An MCP (Model Context Protocol) server for querying a private RAG (Retrieval-Augmented Generation) system with source filtering capabilities.

## Features

- Lists available documentation sources/libraries
- Queries the RAG system with optional source filtering
- Defaults to hybrid mode for optimal search results
- Two-step process similar to context7: discover sources → filtered query

## Installation

1. Activate the virtual environment:
   ```bash
   source /Users/austin/mcp_server/myvenv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

Add the following to your `claude_desktop_config.json`:

### Option 1: Use the wrapped server (recommended for better compatibility)
```json
{
  "mcpServers": {
    "rag-server": {
      "command": "/Users/austin/mcp_server/myvenv/bin/python3",
      "args": ["/Users/austin/mcp_server/rag_mcp_server_wrapped.py"]
    }
  }
}
```

### Option 2: Use the standard server
```json
{
  "mcpServers": {
    "rag-server": {
      "command": "/Users/austin/mcp_server/myvenv/bin/python3",
      "args": ["/Users/austin/mcp_server/rag_mcp_server.py"]
    }
  }
}
```

The wrapped server includes preprocessing to handle malformed JSON from LLMs that may include backticks and escaped quotes.

## Available Tools

1. **list_sources**: Lists all available documentation sources
2. **query_rag**: Queries the RAG system with optional source filtering
   - Default mode: hybrid
   - Optional source filtering for focused searches
   - Automatic input sanitization for malformed LLM requests
3. **get_rag_info**: Get server information and formatting guidelines

## Important: Formatting Guidelines

When using this MCP server, format your parameters correctly:

✅ **Correct Format:**
```json
{
  "query": "What is AfterInc?",
  "sources": ["After Inc"]
}
```

❌ **Incorrect Format (will be auto-corrected):**
```json
{
  "query": "`After Inc game overview mechanics gameplay`",
  "sources": "`[\"After Inc\"]`"
}
```

The server now includes automatic input sanitization to handle malformed requests from LLMs that include backticks or other formatting issues.