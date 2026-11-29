"""Harness: end-to-end conversation latency, old path vs fixed path.

Old path (baseline server.py): add_user -> llm.chat (non-streaming,
waits for the WHOLE reply) -> speak_reply -> tts.speak_chunked.
Fixed path (Hub.converse): llm.chat_stream, speaking each sentence
the moment it completes.

Uses a local mock LLM server whose tokens arrive every 80 ms, and a
FakeTTS that records when speech of each chunk starts. The metric
that matters for perceived speed is time-to-first-speech.
Run with the project venv python."""
import asyncio
import json
import sys
import threading
import time

sys.path.insert(0, ".")  # repo root

from aiohttp import web  # noqa: E402

PIECES = [
    "First sentence lands fast. ",
    "Second one takes longer ",
    "because the model is still thinking. ",
    "And a third one to finish it.",
]
TOKEN_DELAY = 0.08


async def chat(request):
    body = await request.json()
    if body.get("stream"):
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        for tok in PIECES:
            chunk = {"choices": [{"delta": {"content": tok}}]}
            await resp.write(f"data: {json.dumps(chunk)}\n\n".encode())
            await asyncio.sleep(TOKEN_DELAY)
        await resp.write(b"data: [DONE]\n\n")
        await resp.write_eof()
        return resp
    await asyncio.sleep(TOKEN_DELAY * len(PIECES))
    return web.json_response(
        {"choices": [{"message": {"content": "".join(PIECES)}}]}
    )


def _serve():
    async def _run():
        app = web.Application()
        app.router.add_post("/v1/chat/completions", chat)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", 8932).start()
        while True:
            await asyncio.sleep(3600)

    asyncio.run(_run())


class FakeTTS:
    def __init__(self, clock):
        self.clock = clock
        self.spoken = []  # (t_offset, text)

    def speak_chunked(self, text, should_stop=None, barge_in=None):
        self.spoken.append((round(time.time() - self.clock[0], 3), text))


def main():
    threading.Thread(target=_serve, daemon=True).start()
    time.sleep(1.2)

    import server as sv
    from llm import LLM

    llm = LLM(base_url="http://127.0.0.1:8932/v1", api_key="test", system="sys")

    class Stub:
        pass

    def make_stub(clock):
        s = Stub()
        s.lock = threading.Lock()
        s.history = []
        s.cfg = {"llm": {"max_history": 12}}
        s.llm = llm
        s.tts = FakeTTS(clock)
        s._speaking = False
        s._pending_text = None
        s.stop_flag = threading.Event()
        s._active_utt_id = None
        s._latency = {}
        s.events = []
        s.emit = lambda p: s.events.append(p)
        s.emit_state = lambda st: None
        s.active = lambda: True
        s.add_user = sv.Hub.add_user.__get__(s, Stub)
        s.get_reply = sv.Hub.get_reply.__get__(s, Stub)
        s.speak_reply = sv.Hub.speak_reply.__get__(s, Stub)
        s.converse = sv.Hub.converse.__get__(s, Stub)
        s._stage = sv.Hub._stage.__get__(s, Stub)
        s._drain_pending = sv.Hub._drain_pending.__get__(s, Stub)
        return s

    # --- OLD path ---
    clock = [time.time()]
    s1 = make_stub(clock)
    s1.add_user("tell me something")
    reply = s1.get_reply()
    s1.speak_reply(reply)
    deadline = time.time() + 5
    while time.time() < deadline and not s1.tts.spoken:
        time.sleep(0.02)
    time.sleep(0.3)
    print("OLD path: first speech at", s1.tts.spoken[0][0] if s1.tts.spoken else None,
          "| chunks:", s1.tts.spoken)

    # --- NEW path (streaming converse) ---
    clock2 = [time.time()]
    s2 = make_stub(clock2)
    s2.converse("tell me something")
    deadline = time.time() + 5
    while time.time() < deadline and len(s2.tts.spoken) < 3:
        time.sleep(0.02)
    time.sleep(0.3)
    print("NEW path: first speech at", s2.tts.spoken[0][0] if s2.tts.spoken else None,
          "| chunks:", s2.tts.spoken)
    print("NEW path: full reply in history:",
          [m["content"] for m in s2.history if m["role"] == "assistant"])


if __name__ == "__main__":
    main()
