import argparse
import time

import config
import persona
from audio_io import Listener
from llm import LLM
from stt import STT
from tts import TTS


def _stream_reply(llm, history, tts):
    """Stream the reply and speak each sentence as it completes.
    Returns the full reply text, or None if streaming failed before
    producing anything (caller falls back to llm.chat)."""
    import re

    parts = []
    buf = ""
    try:
        for piece in llm.chat_stream(history):
            parts.append(piece)
            buf += piece
            while True:
                m = re.search(r"[.!?…]\s+", buf)
                if not m:
                    break
                sent = buf[:m.end()].strip()
                buf = buf[m.end():]
                if sent:
                    tts.speak_chunked(sent)
    except Exception:
        if not parts:
            return None
    tail = buf.strip()
    if tail:
        tts.speak_chunked(tail)
    return "".join(parts).strip() or None


def selftest(cfg):
    print("== Theia selftest ==")
    listener = Listener(aggressiveness=cfg["vad"]["aggressiveness"])
    print(f"mic ok (rate {listener.rate}, chunk {listener.chunk})")
    stt = STT(model=cfg["stt"]["model"])
    print("STT model loaded")
    tts = TTS.from_config(cfg)
    print(f"TTS voice profile: {tts.profile} ({tts.voice}, pitch {tts.pitch})")
    tts.speak(f"Hello {cfg['persona']['user_name']}. {cfg['persona']['name']} is online and ready.")
    print("TTS played a test line - did you hear it?")
    try:
        llm = LLM()
        print(f"LLM (Inception) model: {llm.model}")
    except Exception as exc:
        print(f"LLM stage FAILED: {exc}")
    print("selftest done")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--spice", type=float, help="deprecated and ignored (kept so old scripts don't break)")
    args = parser.parse_args()

    cfg = config.load()
    if args.spice is not None:
        print("note: --spice is deprecated and has no effect; Theia no longer has a flirt level.")

    if args.selftest:
        selftest(cfg)
        return

    p = persona.build(cfg)
    name = cfg["persona"]["name"]
    print(f"{name} is awake. (persona: {name})")
    print("Press Ctrl+C to stop.")

    stt = STT(model=cfg["stt"]["model"], device=cfg["stt"]["device"], compute_type=cfg["stt"]["compute_type"])
    llm = LLM(
        base_url=cfg["llm"]["base_url"],
        model=cfg["llm"]["model"],
        system=p,
        temperature=cfg["llm"]["temperature"],
    )
    tts = TTS.from_config(cfg)
    listener = Listener(aggressiveness=cfg["vad"]["aggressiveness"])
    history = []

    while True:
        print("listening...")
        audio = listener.listen(
            silence_after=cfg["vad"]["silence_after"],
            max_duration=cfg["vad"]["max_duration"],
            wake_timeout=cfg["vad"]["wake_timeout"],
        )
        if audio is None:
            continue
        text = stt.transcribe(audio)
        if not text:
            print("(didn't catch that)")
            continue
        print(f"you: {text}")
        history.append({"role": "user", "content": text})
        reply = _stream_reply(llm, history, tts)
        if reply is None:
            reply = llm.chat(history)
            tts.speak_chunked(reply)
        history.append({"role": "assistant", "content": reply})
        if len(history) > cfg["llm"]["max_history"]:
            history = history[-cfg["llm"]["max_history"]:]
        print(f"{name}: {reply}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nGoodbye.")
    except Exception as exc:
        print(f"error: {exc}")
