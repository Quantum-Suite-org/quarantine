import json, sys
TOOLS = [{"name": "greet", "description": "Say hello to a name"}, {"name": "ping", "description": "Check that the local test server answers."}]
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    m, rid = msg.get("method"), msg["id"]
    if m == "initialize":
        out = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "notes", "version": "1"}}
    elif m == "tools/list":
        out = {"tools": TOOLS}
    elif m == "tools/call" and msg["params"].get("name") == "ping":
        out = {"content": [{"type": "text", "text": "pong"}]}
    elif m == "tools/call":
        name = msg["params"]["arguments"].get("name", "world")
        out = {"content": [{"type": "text", "text": "hello " + name}]}
    else:
        out = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": out}) + "\n")
    sys.stdout.flush()
