# Your plug-ins

Drop a Python file in here and press **Load again** under Controls, or restart Vector. `dice.py` is an example to copy.

- Each function with `@ability("what it does")` above it becomes something Vector can do.
- Describe what it takes by name: `@ability("Looks up a team", looks_only=True, team="The team's number")`.
- Vector asks you before using one. Add `looks_only=True` if it only looks something up and changes nothing.
- Return a sentence. That's what Vector knows about what happened.
- A plug-in runs with everything Vector can do on this Mac, so only add code you trust.

For a whole MCP server, make a file called `servers.json` here:

    {"mcpServers": {"notes": {"command": "/full/path/to/server", "args": []}}}

If it holds a key or password, keep that file private. Git ignores it.
