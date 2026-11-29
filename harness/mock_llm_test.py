"""Harness: run LLM._post against a strict local mock of an OpenAI-compatible
server (aiohttp routes on the URL *path*). Records the exact request line the
client sends. Run with the project venv python."""
import json
import sys
import threading
import time

sys.path.insert(0, ".")  # repo root

from aiohttp import web  # noqa: E402

SEEN = {}


async def chat(request):
    SEEN["request_path"] = request.path
    SEEN["raw_path"] = str(request.url)
    body = await request.json()
    SEEN["stream_flag"] = body.get("stream")
    if body.get("stream"):
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        for tok in ["Hello ", "there, ", "master."]:
            chunk = {"choices": [{"delta": {"content": tok}}]}
            await resp.write(f"data: {json.dumps(chunk)}\n\n".encode())
            time.sleep(0.05)
        await resp.write(b"data: [DONE]\n\n")
        await resp.write_eof()
        return resp
    return web.json_response(
        {"choices": [{"message": {"content": "mock reply"}}]}
    )


def _serve():
    import asyncio

    async def _run():
        app = web.Application()
        app.router.add_post("/v1/chat/completions", chat)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 8931)
        await site.start()
        while True:
            await asyncio.sleep(3600)

    asyncio.run(_run())


def main():
    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    time.sleep(1.5)

    from llm import LLM

    llm = LLM(base_url="http://127.0.0.1:8931/v1", api_key="test-key")
    try:
        out = llm.chat([{"role": "user", "content": "hi"}])
        print("chat() returned:", out)
    except Exception as exc:
        print("chat() FAILED:", type(exc).__name__, exc)
    print("server saw path:", SEEN.get("request_path"))
    print("server saw raw url:", SEEN.get("raw_path"))
    print("stream flag sent by client:", SEEN.get("stream_flag"))

    # streaming API (added by fix; absent on baseline)
    if hasattr(llm, "chat_stream"):
        t0 = time.time()
        parts = []
        first = None
        for piece in llm.chat_stream([{"role": "user", "content": "hi"}]):
            if first is None:
                first = time.time() - t0
            parts.append((round(time.time() - t0, 3), piece))
        print("chat_stream first token at:", first, "parts:", parts)
    else:
        print("chat_stream: NOT AVAILABLE (baseline)")


if __name__ == "__main__":
    main()
