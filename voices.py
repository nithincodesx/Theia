"""Voice profiles for Theia.

A profile bundles everything needed to make Theia sound a certain way
* today, with no extra installs: an edge-tts voice + rate/pitch/volume
  that `tts.py` uses immediately, and
* later, on the user's own machine: a "design prompt" that can be
  pasted into VoiceStudio (https://voicestudio.sh/, the free
  open-source local voice-design app) to generate a richer local
  version of the same voice. See VOICES.md.

The Marvel-flavoured profiles (friday / mayday / jarvis / ultron) are
STYLE archetypes inspired by those fictional AI assistants. They are
not clones of any actor's voice (Kerry Condon, Paul Bettany, James
Spader or anyone else) -- do not use VoiceStudio's cloning on samples
of real people without their consent.
"""

# The config DEFAULTS for the "tts" section (see config.py). During
# profile resolution, a config value that still equals its default is
# treated as "not explicitly set", so picking a profile actually
# changes the voice; a value the user changed away from the default
# always wins (direct override).
DEFAULT_TTS = {
    "voice": "en-US-EmmaNeural",
    "rate": "+8%",
    "pitch": "+0Hz",
    "volume": "+0%",
}

DEFAULT_PROFILE = "theia"

# Safe, widely available edge-tts voice used when the configured
# voice fails or times out, so Theia never just goes silent.
FALLBACK_VOICE = "en-US-AriaNeural"
FALLBACK_PITCH = "+0Hz"

PROFILES = {
    "theia": {
        "name": "Theia — warm, realistic female (default)",
        "style": "Main voice. Natural, warm, confident female assistant.",
        "voice": "en-US-EmmaNeural",
        "rate": "+8%",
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
    "friday": {
        "name": "FRIDAY — Irish female assistant (style profile)",
        "style": "Archetype: bright, efficient Irish-accented female AI assistant. Not a clone of Kerry Condon.",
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
        "style": "Archetype: youthful, high-energy American female assistant. An original style profile, not any actor's voice.",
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
        "style": "Archetype: composed British male butler-assistant. Not a clone of Paul Bettany.",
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
        "style": "Archetype: deep, deliberate, quietly menacing male AI. Not a clone of James Spader.",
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

    Returns dict(profile, voice, rate, pitch, volume). The selected
    profile supplies the base settings; any tts value the user has
    explicitly changed away from its default overrides the profile
    (so a direct `tts.voice` choice keeps working).
    """
    tts_cfg = tts_cfg or {}
    profile_id = tts_cfg.get("profile") or DEFAULT_PROFILE
    if profile_id not in PROFILES:
        profile_id = DEFAULT_PROFILE
    prof = PROFILES[profile_id]
    out = {
        "profile": profile_id,
        "voice": prof["voice"],
        "rate": prof["rate"],
        "pitch": prof["pitch"],
        "volume": prof["volume"],
    }
    for key in ("voice", "rate", "pitch", "volume"):
        value = tts_cfg.get(key)
        if value and value != DEFAULT_TTS.get(key):
            out[key] = value
    return out
