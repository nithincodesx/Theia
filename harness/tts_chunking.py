"""Harness: speak_chunked timing with stubbed synthesis/playback.

_simulated costs_: synth (edge-tts network) = 0.30 s, streaming play of
one sentence = 0.80 s, cached play = 0.50 s.

Baseline speak_chunked was fully serial: every sentence paid its own
synthesis only after the previous sentence finished playing, so the
listener heard a synth-sized silence between sentences.
Fixed speak_chunked prefetches the next sentence's synthesis while
the current one plays, so cached sentences start instantly.
Run with the project venv python."""
import sys
import threading
import time
from collections import OrderedDict

sys.path.insert(0, ".")  # repo root

import tts as tts_mod

SYNTH = 0.30
STREAM_PLAY = 0.80
CACHED_PLAY = 0.50


def make_tts():
    t = tts_mod.TTS.__new__(tts_mod.TTS)
    t.voice, t.rate, t.volume = "v", "+0%", "+0%"
    t.fade_ms = 0
    t.bus = object()
    t.degraded = False
    t._cache = OrderedDict()
    t._cache_bytes = 0
    t._cache_lock = threading.Lock()
    t._cache_dir = None
    t._eng = None
    t._eng_lock = threading.Lock()
    t.events = []

    def fake_synth(text):
        t.events.append((round(time.time() - t.t0, 2), f"synth {text!r}"))
        time.sleep(SYNTH)
        return b"x" * 100

    def fake_stream(text, should_stop, barge_in, fade_ms=None, cache_key=None):
        t.events.append((round(time.time() - t.t0, 2), f"stream-play {text!r}"))
        time.sleep(STREAM_PLAY)
        if cache_key:
            t._cache_put(cache_key, b"x" * 100)

    def fake_play(data, should_stop, barge_in, fade_ms):
        t.events.append((round(time.time() - t.t0, 2), "play-cached"))
        time.sleep(CACHED_PLAY)

    t._synth_mp3 = fake_synth
    t._speak_stream = fake_stream
    t._play_bytes = fake_play
    return t


TEXT = ("The first sentence of this reply is deliberately made long enough to matter. "
        "The second sentence of this reply is also deliberately made long enough. "
        "The third sentence of this reply is deliberately made long enough too.")

for label, use_prefetch in (("WITHOUT prefetch (baseline behaviour)", False),
                            ("WITH prefetch (fixed)", True)):
    t = make_tts()
    if not use_prefetch:
        t._prefetch = lambda text: None
    t.t0 = time.time()
    t.speak_chunked(TEXT)
    total = time.time() - t.t0
    print(f"{label}: total {total:.2f}s")
    for ts, ev in t.events:
        print(f"   {ts:5.2f}s  {ev}")
