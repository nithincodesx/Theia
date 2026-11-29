<div align="center">

# Theia

**An open-source voice assistant for Windows.**
You talk — she hears you, thinks, and answers back out loud.

[![Build installer](https://github.com/nithincodesx/Theia/actions/workflows/build-installer.yml/badge.svg)](https://github.com/nithincodesx/Theia/actions/workflows/build-installer.yml)
![Platform](https://img.shields.io/badge/platform-Windows-0078D6)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

<img src="docs/images/client-main.webp" alt="Theia client — design preview" width="420">

*The upcoming tray client — design preview. See [Screenshots](#screenshots).*

</div>

---

## What is Theia?

Theia is a fully open-source, local-first voice assistant. The hearing and
speaking run **on your own PC**; only the thinking step calls the cloud
(Inception's Mercury models). She is a sharp, warm, professional assistant
with a natural female voice — **Ava** — and she calls you "boss".

```
mic ─► VAD + RNNoise ─► faster-whisper ─► Mercury 3 ─► edge-tts (Ava)
        (denoise)         (hearing)        (thinking)     (speaking)
```

Replies **stream**: the first sentence is spoken while the rest is still
being written, so conversations feel live instead of turn-based.

## Features

- **Real-time hearing** — faster-whisper with live partial transcripts,
  adaptive endpointing (0.6 s for complete turns, up to 1.5 s for
  unfinished phrasing), and an STT model manager that picks the best
  model your hardware can run.
- **Streaming speech** — sentence-by-sentence TTS with prefetch and a
  natural 130 ms pause between sentences.
- **One brain, one key** — Inception Mercury (`mercury-3` by default).
  A single API key is the only cloud dependency.
- **Voice profiles** — switchable voices with per-profile pitch/rate;
  optional fully-local Piper voices for supported profiles
  (see [VOICES.md](VOICES.md)).
- **Desktop actions** — open apps, control volume, play music, and more,
  behind a permission you control.
- **Optional streaming STT** — a LiveKit + Silero backend for live
  partials (see [CONFIGURATION.md](CONFIGURATION.md)).
- **Benchmark harness** — `benchmark_stt.py` compares WER and latency
  per model and noise mode.
- **Windows installer** — `TheiaSetup.exe` is built automatically by
  GitHub Actions from this repo (PyInstaller + Inno Setup).

## Screenshots

**The web console — ships today.** Theia's own site and live console,
served locally by `server.py` (in `web/`):

| Front page | Console |
|---|---|
| <img src="docs/images/site-front.webp" alt="Theia site — front page" width="420"> | <img src="docs/images/site-console.webp" alt="Theia web console" width="420"> |

**The tray client — in development.** The client currently being
built follows these designs — a tiny, Cortana-scale utility in the
same visual language as the site:

| Main | Settings |
|---|---|
| <img src="docs/images/client-main.webp" alt="Main window" width="380"> | <img src="docs/images/client-settings.webp" alt="Settings" width="380"> |

| Connections | Voices |
|---|---|
| <img src="docs/images/client-connections.webp" alt="Connections" width="380"> | <img src="docs/images/client-voices.webp" alt="Voices — Ava" width="380"> |

| About + Help |
|---|
| <img src="docs/images/client-about.webp" alt="About and Help" width="380"> |

> **Status:** the voice engine in this repo is complete and tested.
> The tray client pictured above is in active development; until it
> ships, Theia runs from the console entry point (and the local web
> console in `web/`) — the installer already packages the engine.

## Quick start

### Option A — Installer (Windows)

1. Download `TheiaSetup.exe` from the
   [latest release](https://github.com/nithincodesx/Theia/releases),
   or build it yourself from the Actions tab
   (**Build Theia installer → Run workflow**) and grab the artifact.
2. Run the installer, open Theia, and paste your
   [Inception API key](https://api.inceptionlabs.ai/) on the
   **Connections** screen — it is tested live before anything else runs.
3. On first run Theia downloads the Whisper hearing model
   (`small`, ≈ 465 MB) once. Then just talk.

### Option B — From source

```bat
git clone https://github.com/nithincodesx/Theia.git
cd Theia
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file with your key:

```
INCEPTION_API_KEY=your_key_here
```

Then:

```bat
python main.py --selftest   :: verify your setup
python main.py              :: start talking
```

Talk when you see `listening...` — Theia auto-detects speech,
transcribes, replies out loud, and keeps the conversation going.

**Requirements:** Windows 10/11, Python 3.11+, a microphone and
speakers, and one Inception API key. The first run needs ~465 MB of
free disk for the hearing model.

## Configuration

Everything lives in `waifu_config.json` (created on first run).
The essentials:

| Key | Default | Meaning |
|---|---|---|
| `persona.name` | `Theia` | her name |
| `persona.user_name` | `boss` | what she calls you |
| `stt.model` | `auto` | `auto` = hardware-based pick; or `tiny` / `base` / `small` / `medium` / `large-v3-turbo` |
| `llm.model` | `mercury-3` | `mercury-2`, `mercury-2.5`, or `mercury-3` |
| `llm.temperature` | `0.8` | higher = more varied replies |
| `tts.profile` | `theia` (Ava) | voice profile — see [VOICES.md](VOICES.md) |

Full reference: [CONFIGURATION.md](CONFIGURATION.md) ·
Architecture: [ARCHITECTURE.md](ARCHITECTURE.md)

## Voices

Theia's voice is **Ava** (`en-US-AvaNeural`, −5% rate) — natural,
warm, and the only voice the client ships with today. The engine also
supports named profiles (pitch/rate variants over edge-tts) and
optional **Piper** local voices: drop a Piper model pair into
`voices/piper/` and select its profile. Details and model links:
[VOICES.md](VOICES.md).

## Project structure

```
main.py          entry point — the conversation loop
audio_io.py      mic capture, VAD, pre-roll, adaptive endpointing
stt.py           faster-whisper hearing (+ model manager)
llm.py           Inception Mercury client (streaming)
tts.py           edge-tts / Piper speech, sentence chunking
voices.py        voice profiles
persona.py       who Theia is
actions.py       desktop actions
server.py        local web console server (web/)
config.py        configuration defaults
packaging/       Inno Setup installer script
theia.spec       PyInstaller spec
.github/         installer build workflow
```

## Development

```bat
python test_phase1.py     :: full test suite (195 checks)
python benchmark_stt.py --models small medium
```

## Roadmap

- [x] Voice engine — streaming STT → LLM → TTS
- [x] Windows installer via GitHub Actions
- [ ] Tray client (Wise-scale, designs above)
- [ ] "Hey Theia" wake word in the tray
- [ ] Custom Piper profile support for user-designed voices

## Contributing

Issues and pull requests are welcome. Please run the test suite
before opening a PR, and keep changes focused — one thing per PR.

## License

[MIT](LICENSE) — do what you like, keep the notice.

---

<div align="center">

Created by **Nithin** · [github.com/nithincodesx](https://github.com/nithincodesx)

</div>
