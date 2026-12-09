"""Minimal stdio MCP client for the ShardBrowser MCP server that is already
registered with this bot. The token is minted from the launcher's own settings
at start; it is never written to a file.
"""
import base64
import hashlib
import hmac
import json
import os
import subprocess
import time
from pathlib import Path

SETTINGS = Path.home() / ".config/shardx-launcher/settings.json"
WRAPPER = Path.home() / ".orca/bots/lead-dev-shardbrowser/scripts/shardx-mcp.sh"


def mint_token():
    secret = json.loads(SETTINGS.read_text(encoding="utf-8"))["api_secret"].encode()
    b64 = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    now = int(time.time())
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = b64(json.dumps(
        {"sub": "shardx-api", "iat": now, "exp": now + 315360000},
        separators=(",", ":"),
    ).encode())
    sig = b64(hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


class MCP:
    def __init__(self):
        env = os.environ.copy()
        env["SHARDX_API"] = env.get("SHARDX_API", "http://127.0.0.1:40325")
        env["SHARDX_TOKEN"] = mint_token()
        self.proc = subprocess.Popen(
            [str(WRAPPER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, env=env, bufsize=1,
        )
        self.next_id = 0
        self.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "tiktok-scheduler", "version": "1"},
        })
        self.notify("notifications/initialized", {})

    def send(self, obj):
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def read(self):
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("MCP server closed")
        msg = json.loads(line)
        if "error" in msg:
            raise RuntimeError(msg["error"])
        return msg

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method, params):
        self.next_id += 1
        wanted = self.next_id
        self.send({"jsonrpc": "2.0", "id": wanted, "method": method, "params": params})
        while True:
            msg = self.read()
            if msg.get("id") == wanted:
                return msg

    def call(self, name, args=None):
        res = self.request("tools/call", {"name": name, "arguments": args or {}})["result"]
        if res.get("isError"):
            raise RuntimeError(f"MCP tool {name} failed")
        text = res["content"][0]["text"]
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return text

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
