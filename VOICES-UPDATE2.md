# Theia — Piper engine + natural default voice update

Scope: (1) optional **Piper TTS engine** wired into the voice
profiles (real local JARVIS, fridaycore-style FRIDAY, MAYDAY), (2)
default voice made **more natural/human** (Ava, relaxed rate,
sentence gaps, speakable-text cleanup). **No changes under `web/`**
(`git diff -- web/` = 0 lines). Nothing pushed; files are ready for
the parent to snapshot-push onto `fix/stt-tts-speed`.

## 1. Piper engine (`voices.py`, `tts.py`)

Profiles gained an engine concept: `engine` ("edge" / "piper") +
`piper_model`. `voices.resolve()` returns both alongside the edge
settings; a config `"engine": "edge"|"piper"` forces the preference.
The edge-tts voice remains every Piper profile's automatic fallback.

| profile | preferred engine | Piper model (in `voices/piper/`) | edge-tts fallback |
|---|---|---|---|
| `jarvis` | piper | `jarvis-medium.onnx` (community model, real movie-style JARVIS; personal/educational use only) | en-GB-RyanNeural |
| `friday` | piper | `en_US-hfc_female-medium.onnx` (fridaycore.win's actual Friday voice) | en-IE-EmilyNeural |
| `mayday` | piper | `en_US-amy-medium.onnx` (young female) | en-US-AnaNeural |
| `theia_piper` (new) | piper | `en_US-lessac-medium.onnx` (fridaycore's other voice, registered as Theia's offline alternate) | en-US-AvaNeural |
| `theia` (default) | edge | — | en-US-AvaNeural |
| `ultron` | edge | — (RVC stack is several GB; does not fit the target PC's disk) | en-US-ChristopherNeural |

How it works in `tts.py`:

- `_piper_command()` resolves the executable lazily, once: `piper`
  on PATH, else `python -m piper` (verified via `--help`); cached.
- `_piper_ready()` = profile prefers piper AND both model files
  (`.onnx` + `.onnx.json`) exist in `voices/piper/` AND the
  executable resolves. `voices.effective_engine()` exposes the same
  files-present logic for tests/tools.
- `speak()` tries Piper first when ready; **any** Piper failure
  (missing exe, missing files, synth error, timeout 30 s) drops
  through to the existing edge-tts chain, which itself ends in the
  Aria fallback voice — Piper can never cause silence.
- `_synth_piper_wav()` runs Piper to a temp WAV (profile rate maps
  to Piper `--length-scale`); `_speak_piper()` caches WAV bytes
  under a `("piper", model, scale, text)` key and plays them via
  `_play_wav_bytes()` — a one-shot ffmpeg decode into the mixer
  with the same stop/barge-in/drain discipline as `_speak_stream`
  (an interruption returns quietly, so the sentence is not retried
  in another engine). `_prefetch()` is engine-aware, so the next
  sentence is synthesized while the current one plays, for both
  engines.
- `requirements.txt`: `piper-tts` added as a **commented optional**
  dependency with install instructions. Justification: it pulls a
  large onnxruntime wheel whose availability varies by platform;
  making it a hard dependency risks breaking the known-good install
  on the user's low-spec PC, and the code degrades gracefully
  without it. Least fragile option.

### Verified download URLs

Checked live against the Hugging Face API file listings on
2026-11-29 (repo path + exact byte size of the `.onnx`; every model
also has its `.onnx.json` beside it):

| model | verified path | .onnx size |
|---|---|---|
| jarvis medium | `jgkawell/jarvis` → `en/en_GB/jarvis/medium/jarvis-medium.onnx` | 63,511,038 B |
| jarvis high (optional) | `jgkawell/jarvis` → `en/en_GB/jarvis/high/jarvis-high.onnx` | 114,199,011 B |
| hfc_female medium | `rhasspy/piper-voices` → `en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx` | 63,221,984 B |
| lessac medium | `rhasspy/piper-voices` → `en/en_US/lessac/medium/en_US-lessac-medium.onnx` | 63,201,294 B |
| amy medium | `rhasspy/piper-voices` → `en/en_US/amy/medium/en_US-amy-medium.onnx` | 63,221,984 B |

Full `resolve/main` URLs are in `VOICES.md` and
`voices/piper/README.txt`. All four medium models ≈ **253 MB**.

## 2. More natural default voice

- `theia` profile: **en-US-EmmaNeural → en-US-AvaNeural** (Microsoft's
  most natural conversational voice), rate **+8% → −5%**. Ava is now
  also the `DEFAULT_TTS` default, the `config.py` default and the
  shipped `waifu_config.json` value (all three must move together,
  or the resolve-override logic would treat the shipped config as an
  explicit Emma choice). Emma is kept as its own `emma` profile at
  its old settings. `server.py`'s backend voice-list labels swapped
  to match ("Theia - Natural Female (default)" = Ava).
- **Sentence gaps:** `speak_chunked()` inserts `SENTENCE_GAP_S =
  0.13` (130 ms) of silence between sentences via `_sentence_pause()`
  (stop/barge-in aware, skipped in degraded mode). Only between
  sentences — first-sentence latency is untouched.
- **Speakable text:** `normalize.to_speakable()` (new) strips emoji,
  markdown emphasis/headings/code ticks, keeps markdown-link labels,
  drops bare URLs, collapses whitespace; applied at `speak()` and
  `speak_chunked()` entry (idempotent). `normalize.py` previously
  only cleaned STT *input*; nothing cleaned what Theia *says*.

## 3. Docs

`VOICES.md` rewritten: engine explanation, updated profile table,
Piper section (install, per-profile verified URLs, drop location,
~250 MB total, rate→length-scale note, no-pitch-on-Piper note),
the **fridaycore.win source note** (Friday = Piper hfc_female +
lessac, Moonshine STT, by dev Israel, distributed via GitHub
Releases), ULTRON edge-only note, natural-voice changes, and the
Jenny note updated to Ava. `voices/piper/README.txt` (new) repeats
the drop instructions + links inside the model folder itself.

## 4. Test evidence

- `py_compile`: voices, tts, normalize, config, server, main,
  test_phase1 — OK.
- **Full suite: 195/195 checks pass** (was 180), run as before:
  `xvfb-run -a .venv/bin/python test_phase1.py` with
  `harness/shims` on PATH. (libportaudio2 had to be re-provisioned
  again: the noble .deb filename had rotated out of the pool
  listing, so the 19.6.0-1 amd64 .deb was extracted and its
  `libportaudio.so.2` installed + ldconfig, as in the previous
  fix.) New/changed checks: Ava default + −5% rate, `emma` profile,
  per-profile engine + Piper-model resolution, engine override,
  Piper-files-absent → `effective_engine` = "edge" fallback,
  `to_speakable` (bold/link/URL/emoji/idempotence), sentence-gap
  constant in the 120–150 ms range. One existing check updated:
  "default profile is theia/emma" → "theia/ava".
- **Piper smoke test** (shim `piper` executable on PATH + dummy
  model files + a byte-collecting fake bus; dummy files removed
  afterwards): jarvis resolves to piper + Ryan fallback;
  `_piper_command()` finds the shim; synth returns a valid WAV
  (11,068 B); `speak()` through Piper delivers **44,096 PCM bytes**
  to the bus — byte-identical to the same WAV converted by ffmpeg
  in a shell; with synth forced to raise, `speak()` falls through
  the whole edge chain (stream → synth+play → file → Aria fallback
  voice) and returns cleanly (edge itself is unreachable from this
  VM — the known SSL WRONG_VERSION_NUMBER limit — but every
  fallback stage fired in order); `_sentence_pause()` measured
  0.14 s and cuts short on stop.
- Not verifiable in this VM: the *real* Piper models' sound (the
  63 MB downloads and a real `piper-tts` install belong on the
  user's PC), and audible playback (no audio device here — the
  playback path was verified to the mixer-bus boundary).

## 5. What the user does on his PC (4 steps)

1. `pip install piper-tts`
2. Download the model pairs (`.onnx` + `.onnx.json`) from the links
   in `VOICES.md` / `voices/piper/README.txt` — start with
   `jarvis-medium` and `en_US-hfc_female-medium` (~125 MB for both).
3. Drop the files into `voices/piper/`, names unchanged.
4. Set `"tts": { "profile": "jarvis" }` (or `friday` / `mayday` /
   `theia_piper`) in `waifu_config.json` and run Theia. Remove the
   files any time to return to the edge-tts fallback voice.
