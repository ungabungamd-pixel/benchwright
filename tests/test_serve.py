"""`benchwright serve`: the OpenAI endpoint Lemonade proxies to. No Lemonade, model or GPU needed."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from benchwright import serve as S
from benchwright.config import load_profile

TOKEN = "t0ken"


@pytest.fixture
def server(monkeypatch, tmp_path):
    monkeypatch.setenv("BENCHWRIGHT_RUNS", str(tmp_path))

    def fake_design(profile, request, q, public):
        q.put(("log", "[ 1/7] reading the request"))
        q.put(("log", "[ 7/7] report, build book, wiring, firmware"))
        q.put(("answer", f"## Benchwright: {request}"))

    monkeypatch.setattr(S, "design", fake_design)
    srv = S.Server(("127.0.0.1", 0), load_profile("gpu-8gb"), TOKEN, "http://127.0.0.1:0")
    srv.public = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def call(srv, path, body=None, token=TOKEN):
    req = urllib.request.Request(srv.public + path, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.headers.get("Content-Type"), r.read().decode()


def test_models_lists_benchwright(server):
    _, body = call(server, "/v1/models")
    assert [m["id"] for m in json.loads(body)["data"]] == ["Benchwright"]


def test_wrong_token_refused(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        call(server, "/v1/models", token="nope")
    assert e.value.code == 401


def test_design_streams_live_view_then_package(server):
    ctype, raw = call(server, "/v1/chat/completions", {
        "model": "Benchwright", "stream": True,
        "messages": [{"role": "user", "content": "design a camera slider under 80 dollars"}]})
    assert ctype.startswith("text/event-stream")
    assert raw.rstrip().endswith("data: [DONE]")
    deltas = [json.loads(line[6:])["choices"][0]["delta"] for line in raw.splitlines() if line.startswith("data: {")]
    thinking = "".join(d.get("reasoning_content", "") for d in deltas)
    answer = "".join(d.get("content") or "" for d in deltas)
    assert "[ 1/7] reading the request" in thinking and "[ 7/7]" in thinking
    assert answer == "## Benchwright: design a camera slider under 80 dollars"


def test_design_without_stream(server):
    _, raw = call(server, "/v1/chat/completions", {
        "model": "Benchwright", "messages": [{"role": "user", "content": "build me a wall bike hook"}]})
    msg = json.loads(raw)["choices"][0]["message"]
    assert msg["content"].startswith("## Benchwright: build me a wall bike hook")
    assert "[ 1/7]" in msg["reasoning_content"]


def test_plain_chat_goes_to_the_general_model(server, monkeypatch):
    seen = {}

    class Resp:
        headers = {"Content-Type": "application/json"}

        def read(self):
            return json.dumps({"choices": [{"message": {"role": "assistant", "content": "PETG is tough."}}]}).encode()

    def fake_passthrough(profile, body):
        seen.update(body)
        return Resp()

    monkeypatch.setattr(S, "chat_passthrough", fake_passthrough)
    _, raw = call(server, "/v1/chat/completions", {
        "model": "Benchwright", "messages": [{"role": "user", "content": "what is PETG good for?"}]})
    assert json.loads(raw)["choices"][0]["message"]["content"] == "PETG is tough."
    assert seen["messages"][-1]["content"] == "what is PETG good for?"


def test_run_files_served_only_inside_runs_root(server, tmp_path):
    (tmp_path / "r1").mkdir()
    (tmp_path / "r1" / "report.md").write_text("# hi", encoding="utf-8")
    _, body = call(server, "/runs/r1/report.md", token=None)
    assert body == "# hi"
    with pytest.raises(urllib.error.HTTPError) as e:
        call(server, "/runs/../../etc/passwd", token=None)
    assert e.value.code == 404


def test_foreign_host_refused(server):
    """DNS rebinding: a page on evil.example resolving to 127.0.0.1 sends Host: evil.example."""
    req = urllib.request.Request(server.public + "/health", headers={"Host": "evil.example"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=10)
    assert e.value.code == 421


def test_run_names_are_unguessable():
    a, b = S.run_name("a slingshot"), S.run_name("a slingshot")
    assert a != b and a.split("-")[-1].isalnum() and len(a.split("-")[-1]) == 16


def test_last_user_text_handles_parts():
    msgs = [{"role": "user", "content": "old"}, {"role": "assistant", "content": "x"},
            {"role": "user", "content": [{"type": "text", "text": "a slingshot"}, {"type": "image_url"}]}]
    assert S.last_user_text(msgs) == "a slingshot"


def test_model_override(monkeypatch):
    monkeypatch.setenv("BENCHWRIGHT_MODEL", "Qwen3.6-35B-A3B-GGUF")
    p = load_profile("gpu-8gb")
    assert {p.model_for(r) for r in ("general", "helper", "coding", "mechanical", "pcb")} == {"Qwen3.6-35B-A3B-GGUF"}
    assert p.model_for("vision") == "Qwen3.5-4B-GGUF"             # the profile's vision model stays
    assert p.name == "gpu-8gb+Qwen3.6-35B-A3B-GGUF" and p.ctx_size == 16384
    monkeypatch.setenv("BENCHWRIGHT_VISION_MODEL", "Qwen3.6-35B-A3B-GGUF")
    assert load_profile("gpu-8gb").distinct_models().keys() == {"Qwen3.6-35B-A3B-GGUF"}


def test_profile_context_size(monkeypatch):
    assert load_profile("gpu-8gb").ctx_size == 16384
    monkeypatch.setenv("BENCHWRIGHT_CTX_SIZE", "0")
    assert load_profile("gpu-8gb").ctx_size is None
