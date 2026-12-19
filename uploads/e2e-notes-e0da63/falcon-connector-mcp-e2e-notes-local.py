import json
import os
import subprocess
import threading
import queue

TOOLS = [
    {
        "name": "e2e_notes_create_note",
        "description": "Create a new note locally for the end-to-end upload check.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "The title of the note."},
                "content": {"type": "string", "description": "The content of the note."}
            },
            "required": ["title", "content"]
        }
    },
    {
        "name": "e2e_notes_list_notes",
        "description": "List all local notes.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
]

class LocalMCPServerConnector:
    def __init__(self):
        self.process = None
        self.lock = threading.Lock()
        self.request_id = 0
        self.response_queue = queue.Queue()
        self.reader_thread = None
        self._start_server()

    def _start_server(self):
        env = os.environ.copy()
        # Start python server.py using stdio
        self.process = subprocess.Popen(
            ["python", "server.py"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env
        )
        self.reader_thread = threading.Thread(target=self._read_output, daemon=True)
        self.reader_thread.start()

    def _read_output(self):
        while self.process and self.process.poll() is None:
            line = self.process.stdout.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
                self.response_queue.put(msg)
            except json.JSONDecodeError:
                # Ignore or handle non-JSON logs from server
                pass

    def send_request(self, method, params=None):
        with self.lock:
            self.request_id += 1
            req_id = self.request_id
            request = {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
            }
            if params is not None:
                request["params"] = params

            try:
                self.process.stdin.write(json.dumps(request) + "\n")
                self.process.stdin.flush()
            except Exception as e:
                return {"ok": False, "error": str(e)}

        # Wait for the response with matching ID
        while True:
            try:
                msg = self.response_queue.get(timeout=10)
                if isinstance(msg, dict) and msg.get("id") == req_id:
                    if "error" in msg:
                        return {"ok": False, "error": str(msg["error"])}
                    return {"ok": True, "result": msg.get("result")}
            except queue.Empty:
                return {"ok": False, "error": "Timeout waiting for MCP server response."}

_connector = None

def get_connector():
    global _connector
    if _connector is None:
        _connector = LocalMCPServerConnector()
    return _connector

def call(name, arguments):
    """
    Forwards each call to the local MCP server via stdio using JSON-RPC.
    """
    connector = get_connector()
    
    # Standard MCP tool call method is usually "tools/call"
    params = {
        "name": name,
        "arguments": arguments if arguments is not None else {}
    }
    
    res = connector.send_request("tools/call", params)
    if not res["ok"]:
        return {"ok": False, "error": res["error"]}

    result_data = res.get("result", {})
    
    # Extract text content if structured according to MCP spec
    if isinstance(result_data, dict):
        if "content" in result_data:
            content_list = result_data["content"]
            texts = []
            for item in content_list:
                if isinstance(item, dict) and item.get("type") == "text":
                    texts.append(item.get("text", ""))
            return {"ok": True, "text": "\n".join(texts) if texts else json.dumps(result_data)}
        return {"ok": True, "text": json.dumps(result_data)}
    
    return {"ok": True, "text": str(result_data)}
