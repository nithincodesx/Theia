# Theia voices

Theia's voices are **profiles** defined in `voices.py`. Pick one in
`waifu_config.json`:

```json
"tts": { "profile": "friday" }
```

Every profile works **today** through edge-tts (free, no API key):
each one maps to a Microsoft neural voice plus rate/pitch settings.
A direct `tts.voice` / `tts.rate` / `tts.pitch` value that you set
away from its default overrides the profile, so manual control keeps
working. If the configured voice ever fails or times out, Theia
retries once with a safe fallback voice (`en-US-AriaNeural`) instead
of going silent.

## The profiles

| id | style | edge-tts voice (today) | rate / pitch |
|---|---|---|---|
| `theia` | Warm, realistic female — the main voice | `en-US-EmmaNeural` | +8% / +0Hz |
| `friday` | FRIDAY-style: bright, efficient Irish female assistant | `en-IE-EmilyNeural` | +6% / +0Hz |
| `mayday` | MAYDAY-style: young, energetic American female | `en-US-AnaNeural` | +4% / +4Hz |
| `jarvis` | JARVIS-style: calm British male assistant | `en-GB-RyanNeural` | −4% / −2Hz |
| `ultron` | ULTRON-style: deep, slow, menacing male | `en-US-ChristopherNeural` | −12% / −28Hz |
| `sonia` | Polished British female | `en-GB-SoniaNeural` | +0% / +0Hz |
| `natasha` | Relaxed Australian female | `en-AU-NatashaNeural` | +2% / +0Hz |

**About the Marvel names:** `friday`, `mayday`, `jarvis` and `ultron`
are *style archetypes* inspired by fictional AI assistants — bright
Irish assistant, calm British butler, deep menacing machine. They are
**not clones of the actors' voices** (Kerry Condon, Paul Bettany,
James Spader). Do not clone a real person's voice without that
person's consent; design a similar *style* instead, as below.

## Getting richer voices with VoiceStudio (local, free)

VoiceStudio — https://voicestudio.sh/ (open source, AGPL,
`debpalash/VoiceStudio` on GitHub) — is a local ElevenLabs-style
alternative: it runs on your own PC, can **design a voice from a text
description**, and can clone a voice from a sample *with the owner's
consent*. Its models are several GB, so it is a desktop install, not
something Theia bundles.

1. **Install VoiceStudio** on your Windows PC from
   https://voicestudio.sh/ and let it download its models.
2. **Design a voice**: open its voice-design flow and paste the
   design prompt for the profile you want. The prompts live in
   `voices.py` (the `voicestudio_prompt` field of each profile) —
   e.g. for FRIDAY: *"A bright young woman with a clear Irish accent:
   efficient, upbeat and precise, like a mission-control assistant
   who is always one step ahead…"*
3. ** audition and save** the generated voice in VoiceStudio under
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
profile now uses Emma (`en-US-EmmaNeural`), which is more natural
and reliable.

## ULTRON metallic effect (optional)

The profile's −28Hz pitch and −12% rate do most of the work through
edge-tts alone. For a more metallic edge you can pass the synthesized
audio through ffmpeg with a light echo/chorus, e.g.
`-af "aecho=0.8:0.7:20:0.15,chorus=0.5:0.9:50:0.4:0.25:2"` in the
decode stage of `tts.py`. It is **not** enabled by default — it also
colours every other sound on that path if applied globally.
