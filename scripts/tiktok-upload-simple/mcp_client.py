"""Minimal stdio MCP client for the ShardBrowser MCP server that is already
registered with this bot. The token is minted from the launcher's own settings
at start; it is never written to a file.
"""
import base64
import hashlib
import hmac
import json
import os
import select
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

    def send(self, obj, deadline=None):
        payload = json.dumps(obj) + "\n"
        if deadline is None:
            self.proc.stdin.write(payload)
            self.proc.stdin.flush()
            return
        fd = self.proc.stdin.fileno()
        blocking = os.get_blocking(fd)
        os.set_blocking(fd, False)
        try:
            pending = payload.encode()
            while pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("MCP observation deadline exceeded")
                _, ready, _ = select.select([], [fd], [], remaining)
                if not ready:
                    raise TimeoutError("MCP observation deadline exceeded")
                try:
                    pending = pending[os.write(fd, pending):]
                except BlockingIOError:
                    continue
        finally:
            os.set_blocking(fd, blocking)

    def read(self, deadline=None):
        # Read complete protocol lines without letting a partial response evade
        # the caller's observation deadline. Keep notification bytes for later.
        pending = getattr(self, "read_buffer", b"")
        while b"\n" not in pending:
            remaining = None if deadline is None else deadline - time.monotonic()
            if remaining is not None and remaining <= 0:
                self.read_buffer = pending
                raise TimeoutError("MCP observation deadline exceeded")
            ready, _, _ = select.select([self.proc.stdout], [], [], remaining)
            if not ready:
                self.read_buffer = pending
                raise TimeoutError("MCP observation deadline exceeded")
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                raise RuntimeError("MCP server closed")
            pending += chunk
        line, self.read_buffer = pending.split(b"\n", 1)
        msg = json.loads(line)
        if "error" in msg:
            raise RuntimeError("MCP protocol error")
        return msg

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method, params, deadline=None):
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError("MCP observation deadline exceeded")
        self.next_id += 1
        wanted = self.next_id
        message = {"jsonrpc": "2.0", "id": wanted, "method": method, "params": params}
        self.send(message, deadline=deadline) if deadline is not None else self.send(message)
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("MCP observation deadline exceeded")
            msg = self.read(deadline)
            if msg.get("id") == wanted:
                return msg

    def call(self, name, args=None, *, deadline=None):
        params = {"name": name, "arguments": args or {}}
        response = self.request("tools/call", params, deadline=deadline) if deadline is not None else self.request("tools/call", params)
        res = response["result"]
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
