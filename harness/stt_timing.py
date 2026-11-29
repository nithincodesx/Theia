"""Harness: STT decode cost on a real speech fixture (bench_fixtures).

Compares the repo's original decode defaults (beam_size=5, best_of=5)
against the fixed defaults (beam_size=1) with the small model on CPU,
and prints the transcript so accuracy can be eyeballed.
Run with the project venv python."""
import sys
import time

sys.path.insert(0, ".")  # repo root

import numpy as np
import scipy.io.wavfile as wavfile

sr, data = wavfile.read("bench_fixtures/00.wav")
print(f"fixture: {sr} Hz, {len(data) / sr:.2f}s, dtype={data.dtype}")
audio = data.astype(np.float32) / 32768.0

from stt import STT, select_model

print("select_model cpu/16GB ->", select_model("auto", {
    "device": "cpu", "compute_type": "int8", "cuda_count": 0,
    "ram_gb": 16, "cpu_count": 8}))

for label, decode in (
    ("beam=5 (old config.py defaults)", {"beam_size": 5, "best_of": 5, "temperature": 0.0,
                                         "vad_filter": True, "condition_on_previous_text": False,
                                         "no_speech_threshold": 0.6}),
    ("beam=1 (fixed defaults)", {"beam_size": 1, "best_of": 1, "temperature": 0.0,
                                 "vad_filter": True, "condition_on_previous_text": False,
                                 "no_speech_threshold": 0.6}),
):
    stt = STT(model="small", device="cpu", compute_type="int8", decode=decode)
    # warm (model already loaded in __init__; first decode pays graph setup)
    t0 = time.time()
    text, info = stt.transcribe_with_info(audio)
    dt = time.time() - t0
    print(f"{label}: {dt:.2f}s  text={text!r}  avg_logprob={info['avg_logprob']:.3f}")
