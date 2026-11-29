# Theia voices

Theia's voices are **profiles** defined in `voices.py`. Pick one in
`waifu_config.json`:

```json
"tts": { "profile": "friday" }
```

Each profile has a preferred **engine**:

- **edge** — edge-tts (Microsoft neural voices, cloud, free, no API
  key, nothing to install).
- **piper** — Piper TTS, a tiny local engine that runs happily on a
  low-spec CPU. The profile names a model file to drop into
  `voices/piper/` (see the Piper section below).

A Piper profile **falls back to its edge-tts voice automatically**
whenever Piper or the model files are missing, and if synthesis
fails mid-reply Theia retries with a safe fallback voice
(`en-US-AriaNeural`) — she never just goes silent. A direct
`tts.voice` / `tts.rate` / `tts.pitch` value that you set away from
its default overrides the profile's edge settings, and
`"engine": "edge"` in the config forces edge-tts even for a Piper
profile.

## The profiles

| id | style | engine | edge-tts voice (fallback / today) | rate / pitch |
|---|---|---|---|---|
| `theia` | Natural, human female — the main voice | edge | `en-US-AvaNeural` | −5% / +0Hz |
| `theia_piper` | The main voice, offline (Piper Lessac) | piper | `en-US-AvaNeural` | −5% / +0Hz |
| `emma` | Friendly female (previous default) | edge | `en-US-EmmaNeural` | +8% / +0Hz |
| `friday` | FRIDAY-style: bright, efficient female assistant | piper | `en-IE-EmilyNeural` | +6% / +0Hz |
| `mayday` | MAYDAY-style: young, energetic American female | piper | `en-US-AnaNeural` | +4% / +4Hz |
| `jarvis` | JARVIS: calm British male assistant | piper | `en-GB-RyanNeural` | −4% / −2Hz |
| `ultron` | ULTRON-style: deep, slow, menacing male | edge | `en-US-ChristopherNeural` | −12% / −28Hz |
| `sonia` | Polished British female | edge | `en-GB-SoniaNeural` | +0% / +0Hz |
| `natasha` | Relaxed Australian female | edge | `en-AU-NatashaNeural` | +2% / +0Hz |

**About the Marvel names:** `friday`, `mayday`, `jarvis` and `ultron`
are *style archetypes* inspired by fictional AI assistants — bright
assistant, calm British butler, deep menacing machine. The edge-tts
renditions are **not clones of the actors' voices** (Kerry Condon,
Paul Bettany, James Spader). The one exception to know about is the
`jarvis` **Piper model**: it is a community-trained model that does
aim at the movie JARVIS sound, shared for **personal/educational
use only** — fine for your own PC, not for a commercial release.
Do not clone a real person's voice without that person's consent.

## Why the default voice changed (more natural, more human)

The default profile now uses **Ava (`en-US-AvaNeural`)** —
Microsoft's most natural, conversational neural voice, in the same
class as Alexa/Siri — at a slightly relaxed **−5% rate** so she
sounds human instead of chirpy. Emma remains available as the
`emma` profile. Two pacing fixes ship with it:

- **Sentence gaps:** chunked playback now leaves a short
  ~130 ms silence between sentences, so multi-sentence replies
  breathe instead of running together robotically. The gap is only
  *between* sentences — the first sentence still starts as early as
  before.
- **Speakable text:** replies are cleaned before synthesis
  (`normalize.to_speakable`): emoji and markdown markers are
  stripped, markdown links keep their label, and bare URLs are
  dropped instead of being read aloud letter by letter.

## Piper: the real local voices (offline, ~250 MB total)

Piper is the engine to use on a low-spec PC: each voice model is a
single ~60 MB file, synthesis runs faster than real time on a plain
CPU, and everything works offline. This is also where the FRIDAY
voice comes from — see the fridaycore note below.

### Install and download (4 steps)

1. **Install the engine** (optional dependency, deliberately not in
   the default `requirements.txt` install because its onnxruntime
   wheel is heavy and platform-dependent):
   `pip install piper-tts` — or put a `piper` binary on PATH. Theia
   finds either automatically; without it, Piper profiles use their
   edge-tts fallback.
2. **Download the model files** for the profiles you want from the
   links below (each model is two files: `.onnx` + `.onnx.json`).
3. **Drop both files into `voices/piper/`** in this repo, keeping
   exactly the file names in the table. That folder has a
   `README.txt` repeating the links.
4. **Select the profile** (`"tts": { "profile": "jarvis" }`) and
   run Theia — she speaks with the local model; delete the files
   and she is back on the edge-tts fallback.

| profile | files to put in `voices/piper/` | size | download (verified on Hugging Face) |
|---|---|---|---|
| `jarvis` | `jarvis-medium.onnx` + `jarvis-medium.onnx.json` | ~61 MB | `jgkawell/jarvis` → `en/en_GB/jarvis/medium/` — https://huggingface.co/jgkawell/jarvis/resolve/main/en/en_GB/jarvis/medium/jarvis-medium.onnx and the same path + `.json`. (Optional `jarvis-high.onnx`, ~109 MB, in `en/en_GB/jarvis/high/`.) |
| `friday` | `en_US-hfc_female-medium.onnx` + `.onnx.json` | ~60 MB | `rhasspy/piper-voices` → https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx and the same path + `.json` |
| `mayday` | `en_US-amy-medium.onnx` + `.onnx.json` | ~60 MB | `rhasspy/piper-voices` → https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx and the same path + `.json` |
| `theia_piper` | `en_US-lessac-medium.onnx` + `.onnx.json` | ~60 MB | `rhasspy/piper-voices` → https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx and the same path + `.json` |

All four medium models together are **~250 MB** of disk. Piper has
no pitch control, so a Piper profile's pitch setting applies only
to its edge-tts fallback; the profile's rate maps onto Piper's
length scale.

**ULTRON stays edge-tts only.** The closer movie-style ULTRON
voices online are RVC voice-conversion models; the RVC runtime is
several GB and does not fit the target PC's free disk, so there is
no Piper model for `ultron` — its pitch-dropped edge-tts profile
(−28 Hz, −12%) is the shipped version.

### Where the FRIDAY voice comes from: fridaycore.win

The FRIDAY setup here follows **fridaycore.win**, a hobby "Friday"
assistant (by a developer named Israel, distributed via GitHub
Releases). Its site states the assistant speaks with **Piper-TTS
using the standard Piper voices en_US-hfc_female and en_US-lessac**
(100% offline), with Moonshine for speech recognition. So FRIDAY's
real source voice is not a movie rip — it is the stock Piper
`hfc_female` voice. That is exactly what the `friday` profile uses,
and `lessac` — fridaycore's other voice — is registered as the
`theia_piper` profile.

## Getting richer voices with VoiceStudio (local, free)

VoiceStudio — https://voicestudio.sh/ (open source, AGPL,
`debpalash/VoiceStudio` on GitHub) — is a local ElevenLabs-style
alternative: it runs on your own PC, can **design a voice from a text
description**, and can clone a voice from a sample *with the owner's
consent*. Its models are several GB, so it is a desktop install for
a bigger machine, not something Theia bundles — on a low-spec PC,
Piper above is the right local engine instead.

1. **Install VoiceStudio** on your Windows PC from
   https://voicestudio.sh/ and let it download its models.
2. **Design a voice**: open its voice-design flow and paste the
   design prompt for the profile you want. The prompts live in
   `voices.py` (the `voicestudio_prompt` field of each profile) —
   e.g. for FRIDAY: *"A bright young woman with a clear Irish accent:
   efficient, upbeat and precise, like a mission-control assistant
   who is always one step ahead…"*
3. **Audition and save** the generated voice in VoiceStudio under
   the profile's name.
4. **Use it in Theia**: VoiceStudio's generated voices are a local
   asset; until a VoiceStudio playback engine is wired into
   `tts.py`, Theia keeps speaking with the profile's edge-tts voice
   above (same character, cloud voice). The design prompts are the
   deliverable that makes the local version reproducible — when you
   have generated voices you like, note their VoiceStudio names next
   to the profile in `voices.py`.

## A note on the Jenny voices

`en-US-JennyNeural` and `en-US-JennyMultilingualNeural` ("Jenny
Multilingual Online (Natural)") are **Microsoft online voices**.
Inside web pages / browser demos they are served through the
browser's speech service and can silently fail or fall back to a
different voice, which is why Jenny can sound wrong or not play at
all on a website. The Theia **client** does not use the browser: it
calls the same voices through the edge-tts API with a 25-second
timeout, retries, and the fallback voice described above. Jenny is
kept in the client's voice list as a legacy option, but the default
profile now uses Ava (`en-US-AvaNeural`), which is more natural
and reliable.

## ULTRON metallic effect (optional)

The profile's −28 Hz pitch and −12% rate do most of the work through
edge-tts alone. For a more metallic edge you can pass the synthesized
audio through ffmpeg with a light echo/chorus, e.g.
`-af "aecho=0.8:0.7:20:0.15,chorus=0.5:0.9:50:0.4:0.25:2"` in the
decode stage of `tts.py`. It is **not** enabled by default — it also
colours every other sound on that path if applied globally.
