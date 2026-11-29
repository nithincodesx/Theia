"""Voice profiles for Theia.

A profile bundles everything needed to make Theia sound a certain way:

* an **engine preference** -- "edge" (edge-tts, cloud, no installs)
  or "piper" (local Piper TTS, tiny CPU models in `voices/piper/`),
* an edge-tts voice + rate/pitch/volume that `tts.py` uses
  immediately, and which is also the automatic fallback whenever the
  Piper engine or its model files are unavailable,
* for Piper profiles, the model file to drop into `voices/piper/`
  (download links in VOICES.md), and
* a "design prompt" that can be pasted into VoiceStudio
  (https://voicestudio.sh/, the free open-source local voice-design
  app) to generate a richer local version of the same voice.

The Marvel-flavoured profiles (friday / mayday / jarvis / ultron) are
STYLE archetypes inspired by those fictional AI assistants. They are
not clones of any actor's voice (Kerry Condon, Paul Bettany, James
Spader or anyone else) -- do not use VoiceStudio's cloning on samples
of real people without their consent. (The `jarvis` Piper model is a
community model shared for personal/educational use; see VOICES.md.)
"""

import os

# The config DEFAULTS for the "tts" section (see config.py). During
# profile resolution, a config value that still equals its default is
# treated as "not explicitly set", so picking a profile actually
# changes the voice; a value the user changed away from the default
# always wins (direct override).
DEFAULT_TTS = {
    "voice": "en-US-AvaNeural",
    "rate": "-5%",
    "pitch": "+0Hz",
    "volume": "+0%",
}

# Directory (inside the repo) where Piper model files live. Each
# model is a pair: `<name>.onnx` + `<name>.onnx.json`.
PIPER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices", "piper")


def piper_model_path(model_file):
    """Absolute path of a Piper model file inside PIPER_DIR, or
    None if the profile has no Piper model."""
    if not model_file:
        return None
    return os.path.join(PIPER_DIR, model_file)


def piper_files_present(model_file):
    """True when both the .onnx model and its .onnx.json config are
    present in PIPER_DIR (Piper needs the pair)."""
    path = piper_model_path(model_file)
    if not path:
        return False
    return os.path.exists(path) and os.path.exists(path + ".json")


def effective_engine(resolved):
    """The engine that will actually be used for a resolved profile:
    "piper" only when the profile prefers Piper AND its model files
    are on disk; otherwise "edge" (the edge-tts fallback voice).
    Whether the piper executable itself is installed is checked
    separately by tts.py, which falls back the same way."""
    if not resolved:
        return "edge"
    if resolved.get("engine") == "piper" and piper_files_present(resolved.get("piper_model")):
        return "piper"
    return "edge"

DEFAULT_PROFILE = "theia"

# Safe, widely available edge-tts voice used when the configured
# voice fails or times out, so Theia never just goes silent.
FALLBACK_VOICE = "en-US-AriaNeural"
FALLBACK_PITCH = "+0Hz"

PROFILES = {
    "theia": {
        "name": "Theia — natural, human female (default)",
        "style": "Main voice. Ava is Microsoft's most natural, conversational neural voice (Alexa/Siri class); a slightly relaxed -5% rate keeps her human instead of chirpy.",
        "engine": "edge",
        "piper_model": None,
        "voice": "en-US-AvaNeural",
        "rate": "-5%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A warm, realistic woman in her late twenties with a natural "
            "American accent: confident, friendly and sharp, like a "
            "brilliant personal assistant. Clear close-mic delivery, "
            "natural breaths and pauses, no announcer tone."
        ),
        "fx": "None.",
    },
    "theia_piper": {
        "name": "Theia (Piper) — Lessac, offline female",
        "style": "Offline alternate of the main voice: Piper en_US-lessac, the second voice fridaycore.win's Friday uses. Selectable once the model files are dropped into voices/piper/ (see VOICES.md). Falls back to Ava (edge-tts) when they are missing.",
        "engine": "piper",
        "piper_model": "en_US-lessac-medium.onnx",
        "voice": "en-US-AvaNeural",
        "rate": "-5%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A warm, realistic woman in her late twenties with a natural "
            "American accent: confident, friendly and sharp, like a "
            "brilliant personal assistant. Clear close-mic delivery, "
            "natural breaths and pauses, no announcer tone."
        ),
        "fx": "None.",
    },
    "emma": {
        "name": "Emma — friendly female (previous default)",
        "style": "The previous main voice, kept as its own profile.",
        "engine": "edge",
        "piper_model": None,
        "voice": "en-US-EmmaNeural",
        "rate": "+8%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A friendly American woman in her late twenties: bright, "
            "warm and upbeat, with clear diction and a helpful, "
            "can-do energy."
        ),
        "fx": "None.",
    },
    "friday": {
        "name": "FRIDAY — Irish female assistant (style profile)",
        "style": "Archetype: bright, efficient Irish-accented female AI assistant. Not a clone of Kerry Condon. Piper voice is en_US-hfc_female -- the actual voice fridaycore.win's Friday speaks with.",
        "engine": "piper",
        "piper_model": "en_US-hfc_female-medium.onnx",
        "voice": "en-IE-EmilyNeural",
        "rate": "+6%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A bright young woman with a clear Irish accent: efficient, "
            "upbeat and precise, like a mission-control assistant who is "
            "always one step ahead. Crisp diction, quick pace, friendly "
            "confidence."
        ),
        "fx": "None.",
    },
    "mayday": {
        "name": "MAYDAY — young, energetic American female (style profile)",
        "style": "Archetype: youthful, high-energy American female assistant. An original style profile, not any actor's voice. Piper voice is en_US-amy, a young-sounding female.",
        "engine": "piper",
        "piper_model": "en_US-amy-medium.onnx",
        "voice": "en-US-AnaNeural",
        "rate": "+4%",
        "pitch": "+4Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A young American woman, early twenties, energetic and "
            "cheerful with a bright, slightly high voice: fast, playful "
            "and alert, like a rescue coordinator who loves her job. "
            "Natural laughter energy, but clean and professional."
        ),
        "fx": "None.",
    },
    "jarvis": {
        "name": "JARVIS — calm British male assistant (style profile)",
        "style": "Archetype: composed British male butler-assistant. The Piper model is the community jgkawell/jarvis voice (personal/educational use only), which does aim at the movie sound; the edge-tts fallback is a style profile only, not a clone of Paul Bettany.",
        "engine": "piper",
        "piper_model": "jarvis-medium.onnx",
        "voice": "en-GB-RyanNeural",
        "rate": "-4%",
        "pitch": "-2Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A calm, impeccably polite British man in his forties: "
            "measured, dry-witted and unflappable, like a perfect "
            "gentleman's assistant. Soft-spoken, precise diction, "
            "relaxed low pitch, never rushed."
        ),
        "fx": "None.",
    },
    "ultron": {
        "name": "ULTRON — deep, slow, menacing male (style profile)",
        "style": "Archetype: deep, deliberate, quietly menacing male AI. Not a clone of James Spader. Edge-tts only: the closer RVC voice-conversion stack is several GB and does not fit the target PC's disk.",
        "engine": "edge",
        "piper_model": None,
        "voice": "en-US-ChristopherNeural",
        "rate": "-12%",
        "pitch": "-28Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A deep male voice, slow and deliberate, calm on the surface "
            "with a cold, menacing undertone: an artificial intelligence "
            "that sounds amused by humans. Low pitch, long pauses, "
            "precise and theatrical delivery."
        ),
        "fx": (
            "edge-tts pitch/rate above do most of the work. For a more "
            "metallic edge, a light chorus/aecho can be added in the "
            "ffmpeg stage (see VOICES.md) -- not enabled by default."
        ),
    },
    "sonia": {
        "name": "Sonia — British female",
        "style": "Alternate realistic female: polished British voice.",
        "engine": "edge",
        "piper_model": None,
        "voice": "en-GB-SoniaNeural",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A polished British woman in her thirties: articulate, warm "
            "and composed, with a calm professional tone and a friendly "
            "edge. Clean studio delivery."
        ),
        "fx": "None.",
    },
    "natasha": {
        "name": "Natasha — Australian female",
        "style": "Alternate realistic female: relaxed Australian voice.",
        "engine": "edge",
        "piper_model": None,
        "voice": "en-AU-NatashaNeural",
        "rate": "+2%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "voicestudio_prompt": (
            "A relaxed Australian woman in her late twenties: friendly, "
            "easygoing and clear, with a natural conversational warmth. "
            "Sounds like a smart friend who happens to run your PC."
        ),
        "fx": "None.",
    },
}


def get_profile(profile_id):
    """Return the profile dict for `profile_id`, or the default
    profile if the id is missing/unknown."""
    if profile_id and profile_id in PROFILES:
        return PROFILES[profile_id]
    return PROFILES[DEFAULT_PROFILE]


def resolve(tts_cfg):
    """Resolve a config "tts" section into concrete synth settings.

    Returns dict(profile, engine, piper_model, voice, rate, pitch,
    volume). The selected profile supplies the base settings,
    including its preferred engine and Piper model; the edge-tts
    voice/rate/pitch/volume are both the edge settings and the
    fallback when Piper is unavailable. Any tts value the user has
    explicitly changed away from its default overrides the profile
    (so a direct `tts.voice` choice keeps working), and a
    `tts.engine` of "edge"/"piper" in the config forces the engine
    preference.
    """
    tts_cfg = tts_cfg or {}
    profile_id = tts_cfg.get("profile") or DEFAULT_PROFILE
    if profile_id not in PROFILES:
        profile_id = DEFAULT_PROFILE
    prof = PROFILES[profile_id]
    out = {
        "profile": profile_id,
        "engine": prof.get("engine", "edge"),
        "piper_model": prof.get("piper_model"),
        "voice": prof["voice"],
        "rate": prof["rate"],
        "pitch": prof["pitch"],
        "volume": prof["volume"],
    }
    for key in ("voice", "rate", "pitch", "volume"):
        value = tts_cfg.get(key)
        if value and value != DEFAULT_TTS.get(key):
            out[key] = value
    engine = tts_cfg.get("engine")
    if engine in ("edge", "piper"):
        out["engine"] = engine
    return out
