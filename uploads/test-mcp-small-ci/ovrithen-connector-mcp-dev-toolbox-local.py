"""mcp-small: one small connector that runs several MCP servers and offers all of their tools.

The package folder holds mcp-small.json (the info file, see ovrithen.server) and the servers it names. Each server is
started over stdio and its tools are offered as server.tool. Standard library only, so the whole connector is one file.
"""
import json
import os
import queue
import subprocess
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
INFO_PATH = Path(os.environ.get("OVRITHEN_MCP_SMALL_INFO") or (HERE / "mcp-small.json"))
TIMEOUT = 30.0
STARTUP_TIMEOUT = 180.0


class Child:
    """One MCP server over stdio: newline-delimited JSON-RPC."""

    def __init__(self, name, command, cwd):
        self.name = name
        self._id = 0
        self._lines = queue.Queue()
        self.proc = subprocess.Popen(
            command, cwd=str(cwd), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self._err = []
        threading.Thread(target=lambda: [self._err.append(l) for l in self.proc.stderr], daemon=True).start()
        threading.Thread(target=self._reader, daemon=True).start()
        self._request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "mcp-small", "version": "1"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})

    def _reader(self):
        for line in self.proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _send(self, msg):
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def _request(self, method, params):
        self._id += 1
        rid = self._id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        while True:
            try:
                line = self._lines.get(timeout=STARTUP_TIMEOUT if method == "initialize" else TIMEOUT)
            except queue.Empty:
                raise RuntimeError(self.name + ": no answer to " + method + " within " + str(int(STARTUP_TIMEOUT if method == "initialize" else TIMEOUT)) + "s; the server said: " + "".join(self._err[-20:])[-2000:])
            if line is None:
                raise RuntimeError(self.name + " stopped")
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") != rid:
                continue
            if "error" in msg:
                raise RuntimeError(self.name + ": " + str(msg["error"].get("message", "error")))
            return msg.get("result", {})

    def tools(self):
        return self._request("tools/list", {}).get("tools", [])

    def invoke(self, tool, arguments):
        return self._request("tools/call", {"name": tool, "arguments": arguments})

    def close(self):
        try:
            self.proc.terminate()
        except OSError:
            pass


def _load_info():
    data = json.loads(INFO_PATH.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("servers"), list) or not data["servers"]:
        raise RuntimeError("mcp-small.json needs schema 1 and a non-empty servers list")
    return data


def _folder_inside(cwd_name):
    folder = (HERE / cwd_name).resolve()
    if HERE != folder and HERE not in folder.parents:
        raise RuntimeError("cwd must be a folder inside the package: " + cwd_name)
    return folder


_PACKAGE_PYTHON_NAMES = ("python", "python3")

def _resolve_command(command):
    """A server started as python uses the package's own python when the hub provides one (OVRITHEN_PACKAGE_PYTHON)."""
    command = list(command)
    own = os.environ.get("OVRITHEN_PACKAGE_PYTHON")
    if own and command and command[0] in _PACKAGE_PYTHON_NAMES:
        command[0] = own
    return command


def _build():
    info = _load_info()
    children, tools = {}, []
    for s in info["servers"]:
        child = Child(s["name"], _resolve_command(s["command"]), _folder_inside(str(s.get("cwd", "."))))
        children[s["name"]] = child
        for t in child.tools():
            ann = t.get("annotations") or {}
            tools.append({
                "name": s["name"] + "." + t["name"],
                "description": t.get("description", ""),
                "readOnly": ann.get("readOnlyHint") is True,
                "input_schema": t.get("inputSchema") or {"type": "object", "properties": {}},
                "_server": s["name"],
                "_tool": t["name"],
            })
    return children, tools


_CHILDREN, _TOOLS = _build()
TOOLS = [{k: v for k, v in t.items() if not k.startswith("_")} for t in _TOOLS]


def call(name, arguments):
    for t in _TOOLS:
        if t["name"] == name:
            res = _CHILDREN[t["_server"]].invoke(t["_tool"], arguments or {})
            text = "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
            return {"ok": not res.get("isError", False), "text": text}
    return {"ok": False, "error": "no tool named " + str(name)}