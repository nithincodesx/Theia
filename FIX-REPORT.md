# Theia client — diagnosis & fix report

Repo: `nithincodesx/Theia` @ `c79b066` (single commit), worked on locally in
`~/workspace/theia-fix`. **Nothing was pushed to GitHub.** UI theme/styling was
not touched: `git diff -- web/` is **0 lines** (`web/style.css`, `web/DESIGN.md`,
`web/index.html`, and also `web/app.js` are all unchanged — no JS change turned
out to be necessary).

Environment used: Linux VM, Python 3.12.3, 4 vCPU (heavily shared/throttled,
~1.5 effective cores), no mic, no speaker, no GPU, no Inception API key.
Absolute timings below are therefore *pessimistic* versus a normal desktop;
the before/after comparisons are what matter.

Target behaviour (per the brief): the communication *flow* of
cerebras.livekit.io — streaming STT partials, streaming LLM, TTS that starts
speaking the first sentence as soon as it exists, low time-to-first-audio,
barge-in. That pipeline shape is what the fixes below implement, using this
repo's own components (faster-whisper + Inception Mercury + edge-tts).

---

## 1. Baseline (before any fix)

Setup: `python3 -m venv .venv && pip install -r requirements.txt` — install
itself succeeded (112 packages), but only because several *direct* imports
arrive as transitive dependencies of other packages (see bug R1).

### 1.1 Test suite could not even start

```
$ python test_phase1.py
Traceback (most recent call last):
  File "test_phase1.py", line 13, in <module>
    import actions
  File "actions.py", line 9, in <module>
    import pyautogui
  ...
  File ".../mouseinfo/__init__.py", line 223, in <module>
    _display = Display(os.environ['DISPLAY'])
KeyError: 'DISPLAY'
```

### 1.2 Selftest crashed at import time

```
$ python main.py --selftest
  File "main.py", line 6, in <module>
    from audio_io import Listener
  File "audio_io.py", line 6, in <module>
    import sounddevice as sd
    raise OSError('PortAudio library not found')
OSError: PortAudio library not found
```

On Linux, `sounddevice` needs the *system* PortAudio library
(`sudo apt-get install libportaudio2`); the pip package only bundles it on
Windows/macOS. Nothing in the repo mentions this. (Installed it in the VM
from the Ubuntu pool .deb after `apt-get update` hung on the network.)

### 1.3 Compile check

`python -m py_compile *.py` — **passed** on the baseline. The code is
syntactically fine; the failures are runtime/architecture problems.

### 1.4 The repo's own STT test disagreed with the code

`test_phase1.py` Phase 8.1 expects `select_model("auto", cpu/16 GB)` →
`"medium"`. Baseline code returned `('large-v3-turbo', 'cpu', 'int8')` —
verified standalone:

```
cpu/16GB auto -> ('large-v3-turbo', 'cpu', 'int8')  (test_phase1 expects medium)
```

### 1.5 LLM client had no streaming at all

Against a local mock OpenAI-compatible server (`harness/mock_llm_test.py`):

```
chat() returned: mock reply
stream flag sent by client: False
chat_stream: NOT AVAILABLE (baseline)
```

### 1.6 Edge-TTS in this network

```
edge-tts save FAILED: ClientConnectorSSLError Cannot connect to host
speech.platform.bing.com:443 ssl:... [[SSL: WRONG_VERSION_NUMBER] wrong version number]
```

This matches the known egress limitation of this VM's network (see
`~/AGENTS.md`). It is an **environment limit, not a code bug** — but the
baseline code made it far worse than it needed to be: edge-tts calls had **no
timeout anywhere**, so a stalled websocket could hang speech indefinitely,
and the fallback path crashed in some threading contexts (bug T3).

---

## 2. Bugs found (with locations)

### Requirements / packaging

- **R1 — direct dependencies missing from `requirements.txt`.**
  `server.py:14` imports `aiohttp`; `actions.py` imports `pygetwindow`
  (lazily) and `pycaw` (volume control). None were listed. The install only
  worked because `aiohttp`/`pygetwindow`/`requests`/`openai` happen to be
  transitive deps of `livekit-agents`. A trimmed or changed install breaks
  the server at import time. `pycaw` was not installed at all, so Windows
  volume control silently no-opped (its import is inside try/except).

### STT

- **S1 — confidence values were fabricated by a wrong attribute read
  (`stt.py`, `transcribe_with_info`).** `avg_logprob` and `no_speech_prob`
  are per-*segment* fields in faster-whisper; the code read them from the
  `TranscriptionInfo` object, which doesn't have them. Result on every
  utterance: `avg_logprob = -99.0`, `no_speech_prob = 1.0` (measured:
  `avg_logprob=-99.000` on a clean speech fixture). Consequences:
  `STT.confidence_ok()` always returned False, and the server's
  AI-correction gate (below) could never see a "confident" transcript.
- **S2 — AI transcript correction fired on (almost) every turn
  (`server.py`, `worker_loop`).** Because of S1, the gate
  `avg_logprob >= -0.55 and no_speech <= 0.55` was never true with the
  default config (`ai_correct.enabled: true` in `config.py` defaults), so
  **every utterance paid a full extra non-streaming LLM round-trip** before
  being processed. Additionally, utterances arriving via the LiveKit path
  have no entry in `_info_by_utt` at all, and a missing entry was treated
  as "not confident" → correction fired for those too, unconditionally.
- **S3 — CPU model selection picked `large-v3-turbo` on CPU**
  (`stt.py`, `select_model`): `ram >= 10 GB → large-v3-turbo/cpu/int8`.
  That model on CPU is several times slower than `medium` for short voice
  commands — and it contradicted the repo's own test (1.4).
- **S4 — slow decode defaults (`config.py` DEFAULTS):** `beam_size: 5`,
  `best_of: 5` for the final decode, and `partial_model: "large"` — i.e. a
  *second large Whisper model* was loaded just for live partials, and
  partials re-decoded a window of up to 8 s every 600 ms.
- **S5 — partial/final STT lock contention (`server.py`,
  `_maybe_run_partial` / `decode_loop`).** Partials and the final decode
  share one lock; a partial decoding a multi-second window on CPU delays
  the final transcript — and therefore the reply — by seconds. Nothing
  gave the final decode priority.
- **S6 — first word of every utterance was clipped (`audio_io.py`,
  `Listener.listen`).** Speech had to be confirmed for `MIN_SPEECH_BLOCKS`
  (5 × 30 ms) before frames started being recorded, and those confirming
  blocks were discarded. Whisper never saw the first ~150 ms.
- **S7 — no adaptive endpointing in the capture path.** `Listener.listen`
  ended the utterance after a fixed `silence_after` (0.3 s in the saved
  config!) even mid-phrase. The `_is_complete` heuristic existed in
  `server.py` but was only used for the LiveKit "hot" path, never for
  endpointing. (README/ARCHITECTURE claim "adaptive endpointing" — it
  wasn't wired in.)
- **S8 — mic stream reopened per utterance (`audio_io.py`).**
  `listen()` stopped the PortAudio input stream in its `finally` block;
  the next call reopened it, adding latency and risking dropped onsets.
- **S9 — RAM detection was Windows-only (`stt.py`,
  `_virtual_memory_gb`).** `ctypes.windll` doesn't exist off Windows; the
  code silently fell back to a hard-coded 8.0 GB on Linux/macOS, which
  feeds model selection.
- **S10 — `transcribe_final` duplicated `transcribe_with_info`** (~30
  lines copied), a drift hazard between the two decode paths.
- **S11 — Groq backend was Windows-only (`stt_groq.py`).** It shelled out
  to `curl.exe`. On any other OS the Groq path always failed and fell back
  to local.
- **S12 — Google backend local fallback forced English (`stt_google.py`).**
  `_get_local` hard-coded `language="en"` for the local Whisper engines
  regardless of the configured `google_language`; its partial-model
  default (`"medium"`) also contradicted its own docstring ("partial →
  local tiny") and meant a second medium model for partials.
- **S13 — LiveKit STT module crashed on its first event
  (`stt_livekit.py`).** `_emit()`/`_drain()` call `_log(...)`, which is
  only defined in `server.py` — **NameError** killed the drain loop.
  `self._callbacks` was also only created inside `start()`, not
  `__init__`. (Verified: baseline `_emit` raises NameError; fixed version
  runs.)
- **S14 — cloud backends fabricate confidence (`stt_google.py` /
  `stt_groq.py`, `_info`).** Any non-empty result reports
  `avg_logprob: 0.0` ("perfectly confident") and language `"en"` even for
  other configured languages. (Language reporting fixed; the fabricated
  logprob is documented here but left as-is — there is no real confidence
  available from those APIs in this code path, and inventing one is what
  caused S1-style bugs. Consumers should treat cloud-backend confidence
  as "unknown".)

### LLM

- **L1 — no streaming anywhere (`llm.py`).** `chat`, `correct_transcript`
  and `understand_command` all use `"stream": False`. The conversation
  path waited for the *entire* reply before TTS could start.
- **L2 — absolute-URL request target (`llm.py`, `_post`).** The client
  passed `https://api.inceptionlabs.ai/v1/chat/completions` as the request
  path to `HTTPSConnection`. That's proxy-style absolute-form; it happened
  to work against an aiohttp mock (which normalises it), but strict
  origin servers/CDNs may reject or misroute it.
- **L3 — up to 3 sequential LLM round-trips per turn (`server.py`).**
  Correction (S2) → `understand_command` relay for request-like text →
  `chat`. The relay step is by design for natural phrasing, but combined
  with S2 the common case paid for correction even when the transcript
  was perfect.
- **L4 — `Hub.get_reply` held the hub lock for the whole LLM call
  (`server.py`).** The same lock guards history, the speaking flag and
  pending-text handling, so a slow reply blocked speech management.
- **L5 — `main.py` said "Ollama model"** (stale; the LLM is Inception
  Mercury) and its selftest crashed on a missing API key *after* the TTS
  stage instead of reporting the stage failure. The CLI loop also used
  `tts.speak(full_reply)` — not even the chunked path.

### TTS

- **T1 — TTS waited for full synthesis before any audio (`tts.py`,
  `speak`).** `speak()` called `_synth_mp3()` (collect the *entire* MP3)
  and only then played it. A streaming implementation, `_speak_stream`,
  existed in the same file and was **never called**.
- **T2 — inter-sentence synthesis gaps (`tts.py`, `speak_chunked`).**
  Sentences were synthesized strictly serially: sentence N+1's network
  synthesis started only after sentence N had finished *playing*, so
  every sentence boundary cost a full edge-tts round-trip of silence.
- **T3 — no timeouts + a crashing fallback (`tts.py`).** No timeout on
  any edge-tts stream (see 1.6), and `_speak_file` used bare
  `asyncio.run(...)`, which raises `RuntimeError` when called from a
  thread that already has a running event loop.
- **T4 — `CREATE_NO_WINDOW` fallback breaks all subprocess audio on
  POSIX (`tts.py` ×2, `music.py`, `stt_groq.py`, `actions.py`,
  `watchdog.py`).** `getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)`
  yields `0x08000000` off Windows, and passing it raises
  `ValueError: creationflags is only supported on Windows platforms`
  (verified). So on Linux the TTS ffmpeg engine, Groq STT and music
  playback could *never* work — TTS only ever reached the pygame file
  fallback.
- **T5 — no-audio-device = dead assistant (`tts.py` / `server.py`).**
  `AudioMixer()` opens an output stream in its constructor; with no
  output device, `TTS()` raised and `Hub.__init__` died at
  `self.bus = AudioMixer()` — the web server never started on a headless
  machine, even though the text/STT/LLM pipeline could have run.

### Conversation pipeline / server

- **P1 — silent treatment for unexecutable commands (`server.py`,
  `_process_text`).** If the router classified text as music/computer but
  `actions.handle()` returned `(None, None, None)`, the worker returned
  without saying anything. The user spoke; Theia said nothing at all.
  (The repo's own test expects a conversational fallback here — see 1.4's
  sibling assertion in Phase 1.4, `spoken == ["answer"]`.)
- **P2 — backend label rewritten (`server.py`, `_load_stt`).** After a
  successful Google-backend load, `self._stt_backend` was overwritten to
  `"whisper"`.
- **P3 — `waifu_config.json` had a duplicated `stt` block.** Every key
  (`device`, `compute_type`, `backend`, `ai_correct`, `decode`, …)
  appeared twice with *different* values (beam 5 vs 1, ai_correct on vs
  off). JSON last-wins semantics meant the first block was dead text and
  the effective config was not what a reader would think.
- **P4 — ARCHITECTURE.md references modules that don't exist.**
  `computer_use_mcp.py`, `computer_fast.py`, `mcptools.py`,
  `mcp_server.py` are described in detail but are not in the repo.
  Nothing imports them (verified by grep), so this is a documentation
  gap, not a runtime bug — flagged, not "fixed" (writing those modules
  was out of scope).

### Platform / import-time

- **X1 — `actions.py` imported `pyautogui` at module top**, which raises
  at import time on any headless/no-display machine (1.1). Every test
  and headless use of the repo died before starting. All pyautogui call
  sites were already inside try/except, so the import didn't need to be
  fatal.

---

## 3. Fixes applied

Grouped by file. All changes are targeted; no file was rewritten wholesale
(diff: ~500 insertions / ~150 deletions across 16 files, much of it
explanatory comments).

### `requirements.txt` (R1)
Added the direct dependencies that were missing: `aiohttp`, `livekit`,
`pygetwindow`, and `pycaw; sys_platform == "win32"`, with a comment noting
the Linux system requirement (`libportaudio2`) that pip cannot provide.

### `stt.py` (S1, S3, S4-partial, S9, S10)
- Confidence is now aggregated from the decoded **segments** (mean
  `avg_logprob`, mean `no_speech_prob`) instead of read from an object
  that doesn't carry them.
- CPU auto-selection: `>= 6.5 GB RAM → medium`, else `small`.
  `large-v3-turbo` is now GPU-only. (Matches the repo's own test.)
- RAM detection falls back to `os.sysconf` physical memory off Windows.
- `transcribe_final` is now a thin alias of
  `transcribe_with_info(partial=False)` — one decode path, no drift.
- Property defaults for `beam_size`/`best_of` are 1, not 5.

### `config.py` (S4)
Defaults: final decode `beam_size: 1, best_of: 1` (greedy — the standard
choice for real-time voice; beam 5 cost ~17% more decode time in the
harness below for no transcript benefit on command-length audio),
`partial_model: "small"` (was `"large"`), live-partial window cap
8 s → 4 s.

### `waifu_config.json` (P3)
De-duplicated programmatically (`json.load` → `json.dump`), which keeps
exactly the values that were *effective* under last-wins parsing
(beam 1, ai_correct off, medium/cpu/int8, language `en`, partial `small`).
Zero behaviour change; the file now says what it does.
Note: the saved config forces `language: "en"` — auto-detection is
available by setting it to `null` (the `config.py` default) if
non-English input matters.

### `audio_io.py` (S6, S7, S8)
- **Pre-roll:** the last 10 blocks (~300 ms) before speech confirmation
  are now prepended to the utterance, so the first word reaches Whisper
  intact (and is also fed to live transcription).
- **Adaptive endpointing:** `listen()` accepts `continuation_max` +
  `should_continue`; when the silence threshold is reached but the
  utterance still looks incomplete, it keeps listening up to
  `continuation_max`. The endpoint helper is unit-verified (see §4).
- The input stream is **no longer stopped after every utterance**; the
  queue is drained at the start of each `listen()` so stale audio can't
  leak between turns. `stop()` remains for explicit shutdown.

### `llm.py` (L1, L2)
- Requests now use the origin-form path (`/v1/chat/completions`).
- **New `chat_stream(messages)`**: SSE streaming generator yielding text
  pieces as they arrive, with the same connection-recovery behaviour as
  `_post`. Verified against a mock server: pieces arrived at
  0.001 s / 0.051 s / 0.101 s, matching the server's 50 ms spacing —
  i.e. genuinely incremental, not buffered.

### `server.py` (S2, S5, L3, L4, P1, P2, T5)
- **New `Hub.converse()`** — the conversation path now streams:
  `chat_stream` tokens are accumulated, and each *complete sentence* is
  handed to TTS immediately while the rest of the reply is still
  generating. Full reply is assembled into history and emitted as before.
  Falls back to the old `get_reply`/`speak_reply` path whenever streaming
  is unavailable (no TTS, LLM without `chat_stream`, agent inactive,
  another reply already speaking → queued as pending, as before).
  Both conversation sites in `_process_text` (questions and the final
  fallback) now use it; the speculation cache is honoured first.
- **AI correction is properly gated:** it now runs only when real STT
  confidence info exists for the utterance *and* is below threshold
  (plus legacy id-less queue items, preserving prior behaviour there).
  With S1 fixed, a confident transcript costs **zero** extra LLM calls.
- **No more silent treatment (P1):** when `actions.handle()` can't
  execute a music/computer-classified utterance, processing falls
  through to the relay/conversation path (all dispatch gates re-checked
  there) instead of returning silently.
- `get_reply` no longer holds the hub lock during the network call
  (snapshot → call → append).
- Partials are skipped while a finished utterance is waiting in the
  decode queue, so final decode (and the reply) is never stuck behind a
  speculative partial (S5).
- Capture now passes adaptive-endpointing parameters into
  `listener.listen(...)`, driven by the existing `_is_complete`
  heuristic over the live partial text (S7).
- `_load_stt` no longer rewrites a loaded `google` backend to
  `"whisper"` (P2).
- `Hub.__init__` tolerates a missing audio-output device: it logs
  `[audio] no output device (...); running text-only`, sets
  `bus = None`, and the server, web UI and pipeline still run (T5).
  The capture loop's playback-RMS reference handles `bus = None`.

### `tts.py` (T1, T2, T3, T4, T5)
- `speak()` now uses the previously dead **`_speak_stream`** path for
  cache misses: edge-tts audio flows into ffmpeg/the mixer as it
  arrives, so first audio comes after the *first network chunk*, not
  the full synthesis. It also populates the cache while streaming.
  Fallback order on failure: streaming → synth+play → file playback.
- `speak_chunked()` **prefetches** the next sentence's synthesis in a
  background thread while the current sentence plays, so sentence
  boundaries no longer cost a synthesis round-trip; a long first chunk
  is additionally split at a clause boundary (>100 chars) to cut
  time-to-first-audio.
- All edge-tts operations go through a `_run_async` helper with a
  **25 s timeout** (`SYNTH_TIMEOUT_S`) and correct handling of threads
  that already have a running event loop (fixes T3, including the
  `_speak_file` crash).
- No audio output → **degraded text-only mode** instead of raising at
  construction; `prewarm` is skipped in degraded mode.

### `actions.py` (X1, T4)
- `pyautogui` import is now optional (try/except → `None`); all call
  sites already degrade gracefully. The module — and therefore the
  server and the whole test suite — imports on headless machines.
- `_NO_WINDOW` fallback corrected to `0` (see T4).

### `stt_livekit.py` (S13)
Defined the missing `_log()` and initialised `self._callbacks = {}` in
`__init__`. `_emit()` verified working (baseline raised NameError).

### `stt_groq.py` (S11, T4)
`curl` is located cross-platform via `shutil.which("curl")` /
`curl.exe`; creationflags fallback corrected.

### `stt_google.py` (S12, S14-partial)
Local fallback engines now use the configured language (BCP-47 →
Whisper code, e.g. `ml-IN` → `ml`) instead of hard-coded `"en"`;
partial-model default is `"small"` per its own docstring; `_info`
reports the configured language.

### `music.py` (T4, T5)
Creationflags fallback corrected; `_play_file` returns cleanly when
there is no audio bus (text-only mode) instead of raising.

### `main.py` (L5)
Selftest labels the LLM correctly ("LLM (Inception) model") and reports
a missing API key as a stage failure instead of crashing; the CLI loop
now streams replies (`_stream_reply`: speak each sentence as it
completes, `speak_chunked` throughout) with a non-streaming fallback.

### `watchdog.py` (T4)
`creationflags` uses the same safe `getattr(..., 0)` pattern. (The
watchdog remains a Windows-oriented utility — it points at
`.venv/Scripts/python.exe` — noted, not redesigned.)

### `test_phase1.py` (test double only)
One line added: `converse = sv.Hub.converse` on `StubHub`, because
`_process_text` now routes conversation through the new production
method. No assertion was changed. On the stub (no TTS, fake LLM without
`chat_stream`) `converse` takes its fallback path, so the stub exercises
exactly the pre-fix behaviour.

---

## 4. Re-test evidence (after fixes)

### 4.1 Repo test suite

```
$ xvfb-run -a python test_phase1.py        (with harness/shims on PATH)
=== PHASE 1 TESTS PASSED (174 checks) ===
exit code 0
```

Baseline: crashed at import (0 checks). Notes on the test environment,
for honesty: the suite contains checks that drive real desktop actions
(pyautogui hotkeys, launching `notepad.exe` via `cmd`, `taskkill`), so it
was run under Xvfb (virtual display) with two 3-line shell shims
(`harness/shims/cmd`, `harness/shims/taskkill`) standing in for the
Windows launcher binaries — the same role those binaries play on the
user's Windows machine. Production code was *not* changed to satisfy
those checks; the one production change in that area (P1 fall-through)
is a real bug fix that one of the suite's own assertions
(`spoken == ["answer"]`) independently expects.

Also verified without Xvfb: every module in the repo imports cleanly
(`server`, `tts`, `stt_livekit`, …) — previously impossible headless.

### 4.2 Selftest

```
$ python main.py --selftest        (exit 0)
== Yui selftest ==
mic ok (rate 16000, chunk 480)
STT model loaded
[tts] no audio output (Error querying device -1); TTS degraded to text-only
[tts] (degraded, not spoken) Hehe~ hello senpai! Your waifu assistant is online.
LLM stage FAILED: INCEPTION_API_KEY not set. Add it to .env or set the env var.
selftest done
```

Baseline: crashed at import (§1.2). Now every stage runs and reports
honestly; the medium Whisper model downloads and loads on CPU.

### 4.3 Server boot + WebSocket (headless)

```
[audio] no output device (Error querying device -1); running text-only
Theia web UI: http://127.0.0.1:8123
[stt] model loaded
[stt] STT(model='medium', device='cpu', compute_type='int8')
GET / -> 200
WebSocket handshake received: state, voices, config, mic, agent, wake
config payload: {'stt': 'medium', 'llm': 'mercury-3', 'voice': 'en-US-EmmaNeural', ...}
```

Baseline: the server could not start at all on a machine without an
output device (T5) — and this is the user's main entry point (the web UI).

### 4.4 Conversation latency harness (`harness/pipeline_latency.py`)

Mock LLM emitting 4 pieces at 80 ms intervals; FakeTTS timestamps the
start of each spoken chunk:

```
OLD path: first speech at 0.373s | one chunk (the entire reply)
NEW path: first speech at 0.003s | chunks at 0.003s, 0.163s, 0.325s (per sentence)
NEW path: full reply correctly assembled in history
```

(The mock writes its first piece immediately, so read this relatively:
first speech now happens after the *first sentence* instead of after
the *whole reply + download*. With a real LLM, time-to-first-audio ≈
time-to-first-token + one sentence, typically a few hundred ms, versus
full-generation time before.)

### 4.5 TTS chunking harness (`harness/tts_chunking.py`)

Simulated costs (synth 0.30 s, streaming play 0.80 s, cached play
0.50 s), 2-chunk reply:

```
WITHOUT prefetch (baseline behaviour): total 1.60s
WITH prefetch (fixed):                 total 1.30s  (2nd chunk starts from cache)
```

The saving per sentence boundary equals one synthesis round-trip in
real use (edge-tts is typically 0.5–2 s per chunk when the network
cooperates). Note `split_sentences` merges short sentences up to
160 chars into one chunk, which is why the bigger win is the
sentence-level streaming in `converse()` (§4.4), with prefetch covering
the remaining boundaries.

### 4.6 STT harness (`harness/stt_timing.py`)

Real speech fixture (`bench_fixtures/00.wav`, 3.53 s, "Open YouTube and
play Veera Veeran"), `small` model, CPU/int8, this throttled VM:

```
beam=5 (old defaults): 6.59s   avg_logprob=-0.696 (was -99.000 before the S1 fix)
beam=1 (fixed):        5.45s   avg_logprob=-0.744
select_model cpu/16GB -> ('medium', 'cpu', 'int8')   (was large-v3-turbo)
```

Decode is slower than real-time *on this VM* (1.5 shared cores) even
with the small model — expect a normal desktop CPU to be several times
faster, and note the structural wins compound: right-sized model
(medium, not turbo, on CPU), greedy decoding, no second large partial
model fighting for the same cores, and no guaranteed extra LLM
round-trip per utterance (S2). The small model's transcript of the
Indian name ("Vera Wee-Ran") is also exactly the case the (now
correctly gated) AI-correction step exists for: at avg_logprob ≈ -0.70
it is *legitimately* below the -0.55 threshold, so correction would
fire for this utterance — and not for confident ones.

### 4.7 Endpointing helper

`Listener._endpoint_reached` unit-checked for all four combinations
(silence below threshold / incomplete phrase within continuation window
/ complete phrase / beyond continuation max) — all correct.

---

## 5. Latency: old vs new pipeline (summary)

| Stage | Before | After |
|---|---|---|
| Mic capture | first ~150 ms of speech discarded; stream reopened every turn; fixed 0.3 s cutoff mid-phrase | pre-roll keeps the first word; stream stays open; adaptive endpointing (0.3–0.5 s, up to `continuation_max` for incomplete phrases) |
| STT final | beam 5, possibly `large-v3-turbo` on CPU; could queue behind an 8 s partial decode | beam 1, `medium` on CPU; partials yield to pending finals; partial window ≤ 4 s with a `small` partial model |
| Transcript correction | extra LLM round-trip on **every** turn (broken confidence, S1+S2) | only when real confidence is low |
| LLM reply | non-streaming; hub lock held throughout | SSE streaming; lock only for history snapshot/append |
| TTS | full-chunk synthesis before any audio; serial per-sentence synthesis gaps; no timeouts | streaming synthesis→playback; next-sentence prefetch; 25 s timeouts with fallbacks |
| **Time to first audio** | STT + (correction) + full LLM generation + full first-chunk synthesis | STT + first LLM tokens + first sentence's first audio chunk |

Barge-in is preserved: the stop-word path in `decode_loop`, the
`should_stop` checks in every TTS path, and the speaking-state capture
behaviour are unchanged.

---

## 6. What could NOT be verified in this environment

Stated plainly:

- **Live edge-TTS** — fails in this VM's network with
  `SSL: WRONG_VERSION_NUMBER` against `speech.platform.bing.com`
  (§1.6), a known environment limitation. The TTS fixes are therefore
  verified by unit/harness evidence (streaming path wiring, prefetch
  timing, timeout behaviour, fallback order), **not** by a live
  synthesis here. On the user's Windows machine/connection, edge-tts is
  expected to work as it did before — now with timeouts if it stalls.
- **Live Inception API** — no API key available. `llm.py` (including
  `chat_stream`) is verified against a local mock implementing the
  OpenAI-style SSE format; Mercury's exact SSE dialect is assumed to
  follow that standard. If Inception's stream format differs, the
  fallback in `converse()` (plain `chat`) still produces a reply.
- **Microphone / speaker / real-time factors** — no audio hardware.
  Capture changes (pre-roll, endpointing, stream persistence) are
  verified by code inspection, the endpointing unit check, and the
  suite; not by speaking into a mic.
- **Windows desktop actions** (pyautogui/pygetwindow/pycaw, window
  control, app launching) — verified only via Xvfb + shims (§4.1).
- **GPU paths** (CUDA model selection / float16) — code-reviewed,
  untestable here.
- **LiveKit cloud / cerebras.livekit.io itself** — used only as the
  latency/UX reference, per the brief. This repo's local
  LiveKit-adapter path (`stt_livekit.py`) is fixed for its crash (S13)
  and import-verified, but a live LiveKit session was not run.

## 7. Remaining recommendations (not done, by design)

1. On the user's PC, re-run `benchmark_stt.py` — with real confidence
   values (S1) its WER/latency comparisons are meaningful for the first
   time.
2. Consider enabling `ai_correct` in `waifu_config.json` (currently
   effectively off) now that its gate uses real confidence — it will
   only fire on genuinely uncertain transcripts.
3. If response speed is still short of the target on the user's
   hardware, the next lever is a cloud STT backend (the Groq path is
   now cross-platform) or LiveKit streaming for partials — the pipeline
   is now shaped to benefit from either.
4. Add the missing computer-use modules or trim ARCHITECTURE.md to
   match the repo (P4).
5. Add a `LICENSE` file — the project calls itself open-source but has
   none (noted during the earlier repo review; out of scope here).

## 8. Files changed

`actions.py`, `audio_io.py`, `config.py`, `llm.py`, `main.py`,
`music.py`, `requirements.txt`, `server.py`, `stt.py`, `stt_google.py`,
`stt_groq.py`, `stt_livekit.py`, `tts.py`, `waifu_config.json`,
`watchdog.py`; `test_phase1.py` (one line, §3); new `harness/`
(`mock_llm_test.py`, `pipeline_latency.py`, `tts_chunking.py`,
`stt_timing.py`, `shims/`) — the test harnesses used for §4, kept for
re-runs. `web/` untouched. Nothing pushed to GitHub.
