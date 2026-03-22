# Agent Instructions for qanoon_om_api

## Working with the Project

### Dependencies

This project uses **UV** for package management. **Never use pip or pip3**.

```bash
# Install dependencies
uv sync

# Add new dependencies
uv add <package>

# Add dev dependencies
uv add <package> --dev

# Reinstall after lock file changes
uv sync
```

### Running Tests

```bash
# Run all tests
uv run pytest tests/

# Run with verbose output
uv run pytest tests/ -v

# Run specific test file
uv run pytest tests/test_client.py
```

### Running the Project

```bash
# Run CLI
uv run python qanoon_om_cli.py <command>

# Run MCP server
uv run python mcp_server.py
```

### Code Quality

Before completing any task, verify:
1. All tests pass: `uv run pytest tests/`
2. Python syntax is valid: `uv run python -m py_compile <file>`

### Code Organization

- Prefer splitting non-trivial features across multiple focused files instead of growing a single large module.
- Keep each file centered on one responsibility so the code stays simpler to review, test, and maintain.
