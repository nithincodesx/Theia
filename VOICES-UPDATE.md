# Theia — persona & voices update

Scope: (1) waifu/girlfriend persona removed, (2) VoiceStudio-based
voice profiles added (FRIDAY / MAYDAY / JARVIS / ULTRON styles + two
extra female voices), (3) TTS voice-failure fallback hardened.
**No changes under `web/`** (`git diff -- web/` = 0 lines). Nothing
pushed; files are ready for the parent to snapshot-push onto
`fix/stt-tts-speed`.

## 1. Persona: waifu removed

| File | Change |
|---|---|
| `persona.py` | Rewritten. Theia is now a sharp, warm, professional-but-personable female AI assistant (competent, direct, light dry wit, short voice replies). All girlfriend/flirt framing and the SPICE_LOW/MED/HIGH blocks are gone. `build()` ignores the legacy `spice` key, so old configs load unchanged. |
| `config.py` | Persona defaults: `user_name` "daddy" → **"boss"**, `spice` removed from defaults (deprecated, ignored if present in a saved config). STT initial_prompt no longer includes "baby, daddy, master". TTS defaults now carry `profile` + `pitch` and default to Emma (see §2). |
| `waifu_config.json` | Same: `user_name` → "boss", `spice` key removed, initial_prompt cleaned, `tts.profile: "theia"` + `tts.pitch` added. |
| `main.py` | `--spice` kept as a deprecated no-op flag (old scripts don't break); selftest greets "Hello boss. Theia is online and ready." and reports the resolved voice profile; startup line no longer prints spice; both TTS constructions use `TTS.from_config`. |
| `server.py` | TTS built via `TTS.from_config` (profile-aware); greeting fallback user_name "daddy" → "boss". |
| `README.md` | Title/description lines only: "# Theia — open-source voice assistant", professional-assistant description, tuning table updated (boss default, spice row removed, `tts.profile` row added, spice-override line removed), voice-options section replaced with a short profile summary pointing to VOICES.md, `cd waifu-assistant` → `cd Theia`. Docs otherwise untouched. |

## 2. Voice profiles (`voices.py`, new)

Each profile has: id, display name, an edge-tts voice + rate/pitch
that works **today**, a VoiceStudio design prompt, and FX notes.
The Marvel names are **style archetypes, not actor clones** (no
Kerry Condon / Paul Bettany / James Spader voice cloning).

| id | edge-tts fallback (today) | rate / pitch |
|---|---|---|
| `theia` (default) | en-US-EmmaNeural | +8% / +0Hz |
| `friday` | en-IE-EmilyNeural (Irish) | +6% / +0Hz |
| `mayday` | en-US-AnaNeural (young) | +4% / +4Hz |
| `jarvis` | en-GB-RyanNeural | −4% / −2Hz |
| `ultron` | en-US-ChristopherNeural | −12% / −28Hz |
| `sonia` | en-GB-SoniaNeural | +0% / +0Hz |
| `natasha` | en-AU-NatashaNeural | +2% / +0Hz |

Wiring: `waifu_config.json` → `tts.profile`; `voices.resolve()`
turns the profile into voice/rate/pitch/volume, and any tts value
the user set away from its default still overrides the profile
(direct `tts.voice` keeps working). `TTS.from_config(cfg)` is used
by both `main.py` and `server.py`; `TTS.set_profile()` switches at
runtime. Pitch is now actually passed to edge-tts in all three
synth paths (streaming, synth+play, file) and is part of the cache
key, so profiles work with the sentence-streaming TTS from the
previous fix. The server's web voice list (`VOICES` in `server.py`,
backend data — not a `web/` change) now offers all profile voices
with neutral labels ("FRIDAY style — Irish Female", etc.); Jenny is
kept as a legacy entry.

`VOICES.md` (new) documents: VoiceStudio install, designing each
profile's voice from its prompt, selecting profiles in Theia, the
not-actor-clones note, and why Jenny/JennyMultilingual (Microsoft
online voices) can silently fail in browsers while the client calls
them via the edge-tts API with timeout + fallback.

## 3. TTS fallback hardening (`tts.py`)

Found: `_speak_stream`'s feed thread **swallowed every edge-tts
exception**, so a bad/retired voice produced a clean, silent reply —
no fallback ever triggered. Fixed:

- Stream feed errors are captured; if a stream ends with an error
  and **zero** audio bytes, `_speak_stream` raises.
- `speak()` now runs the whole chain via `_speak_once(voice, pitch)`;
  on total failure it retries the entire chain once with the safe
  fallback voice (`en-US-AriaNeural`, +0Hz) instead of going silent.

Verified live in this VM (edge-tts is unreachable here — SSL
WRONG_VERSION_NUMBER, the known environment limit): the stream
error surfaced with the real message, synth+play and file playback
were attempted, then the full chain retried with the fallback
voice, and `speak()` returned cleanly in ~1.7 s with no hang.

## Test evidence

- `py_compile`: persona, voices, tts, config, main, server,
  test_phase1 — OK.
- Config/persona smoke checks: defaults load with user_name "boss"
  and no spice; an old-style config dict with `spice: 1.0` builds a
  prompt fine; `voices.resolve` verified for theia/friday/ultron,
  direct-voice override, and unknown-profile fallback.
- **Full suite: 180/180 checks pass** (was 174). Run as before:
  `xvfb-run -a .venv/bin/python test_phase1.py` with
  `harness/shims` on PATH; libportaudio2 had to be re-provisioned
  from the Ubuntu pool .deb (extracted to /tmp/pa + ldconfig), as
  in the previous fix. Test edits were minimal: Phase 7.1's two
  spice-tier assertions became "prompt has no waifu framing" +
  "spice is ignored", its fixture user_name is now "boss", and a
  new Phase 7.3 adds 5 voice-profile checks.
- edge-tts voice *names* could not be live-verified from this VM
  (the voice-list endpoint hits the same SSL failure); all seven
  are long-standing standard entries in Microsoft's edge-tts
  catalog.

## Still to do on the user's Windows PC

- **Design the actual VoiceStudio voices**: install VoiceStudio
  (GB-size models — cannot run in this VM), paste each profile's
  design prompt from `voices.py`, audition, and save. The prompts
  are the deliverable here; until a VoiceStudio playback engine is
  wired into `tts.py`, Theia speaks with each profile's edge-tts
  voice (same character, cloud rendition).
- One real run with mic/speaker + Inception key to hear the new
  default (Emma) and spot-check friday/ultron pitch settings.

## Remaining "waifu" mentions (deliberately left, for the record)

- `waifu_config.json` **filename** and the TTS cache folder name
  `waifu-assistant` — renaming either would break existing installs
  / orphan the audio cache.
- Canned one-line replies in `server.py` / `actions.py` /
  `music.py` still say "master." / "sweetheart." / "daddy." /
  "honey." — outside this task's scope; several are asserted
  verbatim by the test suite, so changing them is its own pass.
- `sfx.py` still has its (default-disabled) giggle/moan clip
  trigger logic.
- Long-form docs (`ARCHITECTURE.md`, `CONFIGURATION.md`,
  `WORKFLOW.md`, etc.) still contain scattered waifu/spice/senpai
  wording; only README's persona-defining lines were updated.
