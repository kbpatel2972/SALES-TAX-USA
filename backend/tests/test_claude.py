"""The optional Claude mode, run against a local stand-in for the API."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.config import settings


@pytest.fixture
def fake_api(monkeypatch):
    seen, replies = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status, content, stop = replies.pop(0)
            body = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": settings.assistant_model, "content": content, "stop_reason": stop, "stop_sequence": None,
                               "usage": {"input_tokens": 1, "output_tokens": 1}} if status == 200 else {"type": "error", "error": {"type": "invalid_request_error", "message": "no"}}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(settings, "anthropic_api_key", "test")
    yield seen, replies
    server.shutdown()


def test_claude_reads_the_library_through_tools(admin, make_company, fake_api):
    seen, replies = fake_api
    replies += [(200, [{"type": "tool_use", "id": "t1", "name": "rule_lookup", "input": {"category": "ECONOMIC_NEXUS", "state": "TX"}}], "tool_use"),
                (200, [{"type": "text", "text": "Potential obligation\nTexas uses $500,000."}], "end_turn")]
    r = admin.post(f"/api/companies/{make_company()}/assistant", json={"question": "What is the Texas limit?"}).json()
    assert (r["mode"], r["kind"], r["lines"]) == ("claude", "Potential obligation", ["Texas uses $500,000."])
    assert "500000" in json.dumps(seen[1]["messages"][-1]) and "VERIFIED" in json.dumps(seen[1]["messages"][-1])


@pytest.mark.parametrize("reply", [(200, [], "refusal"), (400, None, None)])
def test_falls_back_to_the_library(admin, make_company, fake_api, reply):
    fake_api[1].append(reply)
    r = admin.post(f"/api/companies/{make_company()}/assistant", json={"question": "Do I have nexus in Texas?"}).json()
    assert r["mode"] == "library" and r["lines"]
