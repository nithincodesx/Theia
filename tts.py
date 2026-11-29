import asyncio
import hashlib
import os
import queue as _queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import OrderedDict

import edge_tts
import pygame
import re

from audio_bus import AudioMixer
from normalize import to_speakable

import voices as _voices

_CACHE_MAX_ITEMS = 1024
_CACHE_MAX_BYTES = 512 * 1024 * 1024
_WRITE_CHUNK = 32768
_CACHE_DIR_ENV = "WAI_TTS_CACHE_DIR"
_DEFAULT_CACHE_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
    "waifu-assistant",
    "tts-cache",
)


def split_sentences(text, limit=160):
    pieces = re.split(r"(?<=[.!?…])\s+", text.strip())
    parts = []
    current = ""
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        while len(piece) > limit:
            cut = piece.rfind(" ", 0, limit)
            if cut < 0:
                cut = limit
            parts.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        if not piece:
            continue
        if current and len(current) + len(piece) + 1 > limit:
            parts.append(current)
            current = piece
        else:
            current = (current + " " + piece).strip() if current else piece
    if current:
        parts.append(current)
    return parts or [text]


def _run_async(coro_fn, timeout=None):
    """Run an async callable to completion from sync code, whether or
    not the calling thread already has a running event loop, with an
    optional overall timeout (edge-tts streams previously had NO
    timeout at all -- a stalled websocket hung speech forever)."""

    async def _wrapped():
        if timeout:
            return await asyncio.wait_for(coro_fn(), timeout=timeout)
        return await coro_fn()

    try:
        return asyncio.run(_wrapped())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(_wrapped())
        finally:
            asyncio.set_event_loop(None)
            loop.close()


SYNTH_TIMEOUT_S = 25.0
PIPER_TIMEOUT_S = 30.0

# Short silence inserted between sentences during chunked playback,
# so replies do not run together robotically. Only between sentences:
# time-to-first-audio is unaffected.
SENTENCE_GAP_S = 0.13


class TTS:
    def __init__(self, voice="en-US-AvaNeural", rate="-5%", pitch="+0Hz", volume="+0%", bus=None, profile=None, engine=None, piper_model=None):
        if profile is not None:
            # Resolve the named voice profile (see voices.py); values
            # explicitly set away from their defaults still win.
            resolved = _voices.resolve(
                {"profile": profile, "voice": voice, "rate": rate, "pitch": pitch, "volume": volume}
            )
            voice = resolved["voice"]
            rate = resolved["rate"]
            pitch = resolved["pitch"]
            volume = resolved["volume"]
            if engine is None:
                engine = resolved["engine"]
            if piper_model is None:
                piper_model = resolved["piper_model"]
            self.profile = resolved["profile"]
        else:
            self.profile = None
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self.volume = volume
        # Preferred engine ("edge" or "piper") and the Piper model
        # file for piper profiles. Piper is strictly an upgrade path:
        # any problem with it falls back to the edge-tts voice above.
        self.engine_pref = engine or "edge"
        self.piper_model = piper_model
        self._piper_cmd_cache = None
        self._piper_cmd_checked = False
        self.fade_ms = 900
        self.degraded = False
        if bus is not None:
            self.bus = bus
        else:
            try:
                self.bus = AudioMixer()
            except Exception as exc:
                # No audio output device (headless box, CI, remote
                # session): previously this raised and killed the
                # whole assistant at startup. Degrade to text-only
                # instead so the STT/LLM pipeline still runs.
                print(f"[tts] no audio output ({exc}); TTS degraded to text-only")
                self.bus = None
                self.degraded = True
        try:
            pygame.mixer.init()
        except Exception as exc:
            if self.bus is None:
                self.degraded = True
            else:
                raise RuntimeError("Could not init audio output. Check your speakers/audio device.") from exc
        self._cache = OrderedDict()
        self._cache_bytes = 0
        self._cache_lock = threading.Lock()
        self._cache_dir = os.environ.get(_CACHE_DIR_ENV, _DEFAULT_CACHE_DIR)
        try:
            os.makedirs(self._cache_dir, exist_ok=True)
        except Exception:
            self._cache_dir = None
        self._eng = None
        self._eng_lock = threading.Lock()

    @classmethod
    def from_config(cls, cfg, bus=None):
        """Build a TTS from a full config dict, resolving the
        configured voice profile (tts.profile) into engine/piper
        model + voice/rate/pitch/volume, with explicit
        tts.voice/rate/pitch/volume values as direct overrides.
        See voices.resolve."""
        resolved = _voices.resolve((cfg or {}).get("tts", {}))
        return cls(
            voice=resolved["voice"],
            rate=resolved["rate"],
            pitch=resolved["pitch"],
            volume=resolved["volume"],
            bus=bus,
            profile=resolved["profile"],
            engine=resolved["engine"],
            piper_model=resolved["piper_model"],
        )

    def set_voice(self, voice, rate=None, pitch=None, volume=None):
        self.voice = voice
        if rate:
            self.rate = rate
        if pitch:
            self.pitch = pitch
        if volume:
            self.volume = volume

    def set_profile(self, profile_id):
        """Switch to a named voice profile from voices.py."""
        resolved = _voices.resolve({"profile": profile_id})
        self.profile = resolved["profile"]
        self.engine_pref = resolved["engine"]
        self.piper_model = resolved["piper_model"]
        self.voice = resolved["voice"]
        self.rate = resolved["rate"]
        self.pitch = resolved["pitch"]
        self.volume = resolved["volume"]

    # -- persistent ffmpeg engine ------------------------------------------

    def _ensure_engine(self):
        if self.bus is None:
            return False
        with self._eng_lock:
            if self._eng is not None and self._eng["proc"].poll() is None:
                return True
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                ["ffmpeg", "-loglevel", "error", "-f", "mp3", "-i", "pipe:0",
                 "-f", "s16le", "-ar", "44100", "-ac", "2", "pipe:1"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            src = self.bus.source()
            eng = {"proc": proc, "src": src, "stop": False}
            self._eng = eng
            threading.Thread(target=self._pump_engine, args=(eng,), daemon=True).start()
            return True

    def _pump_engine(self, eng):
        try:
            while not eng["stop"]:
                data = eng["proc"].stdout.read(8192)
                if not data:
                    break
                eng["src"].write(data)
        except Exception:
            pass

    def _teardown_engine(self):
        with self._eng_lock:
            eng = self._eng
            self._eng = None
            if eng is None:
                return
            eng["stop"] = True
            try:
                eng["proc"].kill()
            except Exception:
                pass
            try:
                eng["src"].close()
            except Exception:
                pass
            self.bus.remove(eng["src"])

    # -- audio cache -------------------------------------------------------

    def _cache_path(self, key):
        if not self._cache_dir:
            return None
        h = hashlib.sha1(repr(key).encode("utf-8", "replace")).hexdigest()
        return os.path.join(self._cache_dir, h + ".mp3")

    def _cache_get(self, key):
        with self._cache_lock:
            data = self._cache.get(key)
            if data is not None:
                return data
        p = self._cache_path(key)
        if p and os.path.exists(p):
            try:
                with open(p, "rb") as f:
                    data = f.read()
                if data:
                    self._cache_put(key, data)
                    return data
            except Exception:
                pass
        return None

    def _cache_put(self, key, data):
        with self._cache_lock:
            if key in self._cache:
                self._cache_bytes -= len(self._cache[key])
                del self._cache[key]
            self._cache[key] = data
            self._cache_bytes += len(data)
            while len(self._cache) > _CACHE_MAX_ITEMS or self._cache_bytes > _CACHE_MAX_BYTES:
                _k, v = self._cache.popitem(last=False)
                self._cache_bytes -= len(v)
        p = self._cache_path(key)
        if p:
            try:
                with open(p, "wb") as f:
                    f.write(data)
            except Exception:
                pass

    def _synth_mp3(self, text, voice=None, pitch=None):
        chunks = []

        async def gen():
            comm = edge_tts.Communicate(
                text, voice or self.voice,
                rate=self.rate, pitch=pitch or self.pitch, volume=self.volume,
            )
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])

        _run_async(gen, timeout=SYNTH_TIMEOUT_S)
        return b"".join(chunks)

    # -- Piper engine (optional, local) --------------------------------
    # Profiles whose preferred engine is "piper" (jarvis / friday /
    # mayday / theia_piper) speak through local Piper models in
    # voices/piper/ when everything Piper needs is present. Piper is
    # strictly an upgrade path: a missing executable, missing model
    # files or a synthesis failure falls back to the profile's
    # edge-tts voice in speak(), never to silence.

    def _piper_command(self):
        """Resolve how to invoke Piper, once, lazily: the `piper`
        binary on PATH, else `python -m piper`. None when Piper is
        not installed."""
        if self._piper_cmd_checked:
            return self._piper_cmd_cache
        self._piper_cmd_checked = True
        exe = shutil.which("piper")
        if exe:
            self._piper_cmd_cache = [exe]
            return self._piper_cmd_cache
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                [sys.executable, "-m", "piper", "--help"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=15, creationflags=creationflags,
            )
            if proc.returncode == 0:
                self._piper_cmd_cache = [sys.executable, "-m", "piper"]
        except Exception:
            pass
        return self._piper_cmd_cache

    def _piper_ready(self):
        """True when this profile prefers Piper and everything Piper
        needs is actually present: model files on disk and a runnable
        piper executable."""
        if self.engine_pref != "piper" or not self.piper_model:
            return False
        if not _voices.piper_files_present(self.piper_model):
            return False
        return self._piper_command() is not None

    def _piper_length_scale(self):
        """Map the edge-tts style rate ("+6%", "-5%") onto Piper's
        length scale (higher = slower)."""
        try:
            pct = float(str(self.rate).strip().rstrip("%"))
        except (TypeError, ValueError):
            return 1.0
        return min(2.0, max(0.5, 1.0 / (1.0 + pct / 100.0)))

    def _piper_cache_key(self, text):
        return ("piper", self.piper_model, f"{self._piper_length_scale():.3f}", text)

    def _synth_piper_wav(self, text):
        """Synthesize `text` with Piper into WAV bytes. Raises on any
        failure so speak() can fall back to edge-tts."""
        cmd = self._piper_command()
        model = _voices.piper_model_path(self.piper_model)
        if not cmd or not model:
            raise RuntimeError("piper is not available")
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        data = b""
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(
                cmd + ["-m", model, "-f", tmp,
                       "--length-scale", f"{self._piper_length_scale():.3f}"],
                input=text.encode("utf-8"),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=PIPER_TIMEOUT_S, check=True,
                creationflags=creationflags,
            )
            with open(tmp, "rb") as f:
                data = f.read()
        finally:
            try:
                os.unlink(tmp)
            except Exception:
                pass
        if not data:
            raise RuntimeError("piper produced no audio")
        return data

    def _speak_piper(self, text, should_stop, barge_in, fade_ms):
        key = self._piper_cache_key(text)
        data = self._cache_get(key)
        if data is None:
            data = self._synth_piper_wav(text)
            self._cache_put(key, data)
        self._play_wav_bytes(data, should_stop, barge_in, fade_ms)

    def _play_wav_bytes(self, data, should_stop, barge_in, fade_ms):
        """Play WAV bytes through the mixer via a one-shot ffmpeg
        decode to the mixer's raw format (same playback discipline
        as _speak_stream: stop/barge-in aware, drains before return,
        and a user interruption returns quietly instead of raising,
        so callers do not retry the sentence with another engine)."""
        if self.bus is None:
            raise RuntimeError("no audio output available")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
             "-f", "s16le", "-ar", "44100", "-ac", "2", "pipe:1"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        q = _queue.Queue()
        sentinel = object()
        src = self.bus.source()

        def feed():
            try:
                proc.stdin.write(data)
                proc.stdin.close()
            except Exception:
                pass

        def read_pipe():
            try:
                while True:
                    chunk = proc.stdout.read(8192)
                    if not chunk:
                        break
                    q.put(chunk)
            except Exception:
                pass
            finally:
                q.put(sentinel)

        threading.Thread(target=feed, daemon=True).start()
        threading.Thread(target=read_pipe, daemon=True).start()

        interrupted = False
        while True:
            if should_stop is not None and should_stop():
                interrupted = True
                break
            try:
                chunk = q.get(timeout=0.05)
            except _queue.Empty:
                if barge_in is not None and barge_in.hear_speech():
                    interrupted = True
                    break
                continue
            if chunk is sentinel:
                break
            src.write(chunk)
        if interrupted:
            while True:
                try:
                    q.get_nowait()
                except _queue.Empty:
                    break
        else:
            src.finish(self.fade_ms if fade_ms is None else fade_ms)
            if not src.wait_empty(should_stop=should_stop):
                interrupted = True
        try:
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        src.close()
        self.bus.remove(src)

    def _play_bytes(self, data, should_stop, barge_in, fade_ms):
        if not self._ensure_engine():
            raise RuntimeError("no audio output available")
        eng = self._eng
        try:
            for i in range(0, len(data), _WRITE_CHUNK):
                eng["proc"].stdin.write(data[i:i + _WRITE_CHUNK])
            eng["proc"].stdin.flush()
            eng["proc"].stdin.close()
            eng["proc"].wait(timeout=30)
        except Exception:
            self._teardown_engine()
            raise
        src = eng["src"]
        src.finish(self.fade_ms if fade_ms is None else fade_ms)

        def _stop():
            if should_stop is not None and should_stop():
                return True
            if barge_in is not None and barge_in.hear_speech():
                return True
            return False

        if not src.wait_empty(should_stop=_stop):
            self._teardown_engine()

    def prewarm(self, phrases):
        if self.degraded:
            return

        def job():
            for p in phrases:
                key = (self.voice, self.rate, self.pitch, self.volume, p)
                if self._cache_get(key) is not None:
                    continue
                try:
                    data = self._synth_mp3(p)
                    if data:
                        self._cache_put(key, data)
                except Exception:
                    pass

        threading.Thread(target=job, daemon=True).start()

    def speak(self, text, should_stop=None, barge_in=None, fade_ms=None):
        text = to_speakable(text)
        if not text:
            return
        if self.degraded or self.bus is None:
            print(f"[tts] (degraded, not spoken) {text}")
            return
        if self._piper_ready():
            try:
                self._speak_piper(text, should_stop, barge_in, fade_ms)
                return
            except Exception as exc:
                # Piper is an upgrade path, never a single point of
                # failure: drop through to the edge-tts chain below.
                print(f"[tts] piper failed ({exc}); falling back to edge-tts voice {self.voice}")
        try:
            self._speak_once(text, self.voice, self.pitch, should_stop, barge_in, fade_ms)
        except Exception as exc:
            # The configured voice itself may be the problem (unknown
            # voice name, voice retired, service rejecting it). Every
            # stage above retries with the SAME voice, so without this
            # last step a bad voice meant total silence. Retry the
            # whole chain once with the safe fallback voice.
            fallback = _voices.FALLBACK_VOICE
            if self.voice == fallback:
                print(f"[tts] speech failed ({exc}); no fallback left")
                return
            print(f"[tts] speech failed with voice {self.voice} ({exc}); retrying with fallback voice {fallback}")
            try:
                self._speak_once(text, fallback, _voices.FALLBACK_PITCH, should_stop, barge_in, fade_ms)
            except Exception as exc2:
                print(f"[tts] fallback voice also failed ({exc2})")

    def _speak_once(self, text, voice, pitch, should_stop, barge_in, fade_ms):
        key = (voice, self.rate, pitch, self.volume, text)
        cached = self._cache_get(key)
        if cached is not None:
            self._play_bytes(cached, should_stop, barge_in, fade_ms)
            return
        try:
            # Stream synthesis -> ffmpeg -> mixer so the first audio
            # is heard as soon as edge-tts yields its first chunk,
            # instead of after the whole chunk has been synthesized
            # (the old _synth_mp3-then-play path). The stream also
            # fills the cache for repeats.
            self._speak_stream(text, should_stop, barge_in, fade_ms=fade_ms, cache_key=key, voice=voice, pitch=pitch)
        except Exception as exc:
            print(f"[tts] stream failed ({exc}); falling back to synth+play")
            try:
                data = self._synth_mp3(text, voice=voice, pitch=pitch)
                if data:
                    self._cache_put(key, data)
                    self._play_bytes(data, should_stop, barge_in, fade_ms)
                    return
            except Exception as exc2:
                print(f"[tts] synth+play failed ({exc2}); falling back to file playback")
            self._speak_file(text, should_stop, barge_in, voice=voice, pitch=pitch)

    def _prefetch(self, text):
        """Synthesize `text` into the cache in the background so the
        next speak() of it starts playing instantly."""
        if self._piper_ready():
            pkey = self._piper_cache_key(text)
            if self._cache_get(pkey) is not None:
                return

            def piper_job():
                try:
                    data = self._synth_piper_wav(text)
                    if data:
                        self._cache_put(pkey, data)
                except Exception:
                    pass

            threading.Thread(target=piper_job, daemon=True).start()
            return
        key = (self.voice, self.rate, self.pitch, self.volume, text)
        if self._cache_get(key) is not None:
            return

        def job():
            try:
                data = self._synth_mp3(text)
                if data:
                    self._cache_put(key, data)
            except Exception:
                pass

        threading.Thread(target=job, daemon=True).start()

    def _sentence_pause(self, should_stop, barge_in):
        """Brief natural pause between sentences (SENTENCE_GAP_S).
        Returns True when the pause was cut short by a stop or
        barge-in request."""
        deadline = time.time() + SENTENCE_GAP_S
        while time.time() < deadline:
            if should_stop is not None and should_stop():
                return True
            if barge_in is not None and barge_in.hear_speech():
                return True
            time.sleep(0.02)
        return False

    def speak_chunked(self, text, should_stop=None, barge_in=None):
        chunks = split_sentences(to_speakable(text))
        # If the first chunk is long, break it at a clause boundary so
        # the first audio starts sooner (time-to-first-audio).
        if chunks and len(chunks[0]) > 100:
            head = chunks[0]
            cut = -1
            for sep in (", ", "; ", " — ", ": "):
                idx = head.find(sep, 30)
                if idx > 0 and (cut < 0 or idx < cut):
                    cut = idx + len(sep)
            if cut > 0:
                chunks = [head[:cut].strip(), head[cut:].strip()] + chunks[1:]
        last = len(chunks) - 1
        for i, chunk in enumerate(chunks):
            if should_stop is not None and should_stop():
                break
            # Prefetch the next sentence while this one plays, so
            # there is no synthesis gap between sentences.
            if i + 1 < len(chunks):
                self._prefetch(chunks[i + 1])
            fade = self.fade_ms if i == last else 0
            self.speak(chunk, should_stop, barge_in, fade_ms=fade)
            if should_stop is not None and should_stop():
                break
            # Natural breathing gap between sentences, so a
            # multi-sentence reply does not run together like a
            # robot reading a run-on sentence.
            if i < last and not self.degraded:
                if self._sentence_pause(should_stop, barge_in):
                    break

    def _speak_stream(self, text, should_stop, barge_in, fade_ms=None, cache_key=None, voice=None, pitch=None):
        if self.bus is None:
            raise RuntimeError("no audio output available")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-f", "mp3", "-i", "pipe:0",
             "-f", "s16le", "-ar", "44100", "-ac", "2", "pipe:1"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        q = _queue.Queue()
        sentinel = object()
        src = self.bus.source()
        collected = bytearray() if cache_key else None
        feed_error = []
        produced = [0]

        def feed():
            try:
                async def gen():
                    comm = edge_tts.Communicate(
                        text, voice or self.voice,
                        rate=self.rate, pitch=pitch or self.pitch, volume=self.volume,
                    )
                    async for chunk in comm.stream():
                        if chunk["type"] == "audio":
                            proc.stdin.write(chunk["data"])
                            if collected is not None:
                                collected.extend(chunk["data"])
                _run_async(gen, timeout=SYNTH_TIMEOUT_S)
            except Exception as exc:
                # Previously swallowed: a failed voice/service looked
                # exactly like a successful silent reply. Record it so
                # the caller can fall back to another voice.
                feed_error.append(exc)
            finally:
                try:
                    proc.stdin.close()
                except Exception:
                    pass

        def read_pipe():
            try:
                while True:
                    data = proc.stdout.read(8192)
                    if not data:
                        break
                    produced[0] += len(data)
                    q.put(data)
            except Exception:
                pass
            finally:
                q.put(sentinel)

        threading.Thread(target=feed, daemon=True).start()
        threading.Thread(target=read_pipe, daemon=True).start()

        interrupted = False
        while True:
            if should_stop is not None and should_stop():
                interrupted = True
                break
            try:
                data = q.get(timeout=0.05)
            except _queue.Empty:
                if barge_in is not None and barge_in.hear_speech():
                    interrupted = True
                    break
                continue
            if data is sentinel:
                break
            src.write(data)
        if interrupted:
            while True:
                try:
                    q.get_nowait()
                except _queue.Empty:
                    break

        if not interrupted:
            src.finish(self.fade_ms if fade_ms is None else fade_ms)
            drained = src.wait_empty(should_stop=should_stop)
            if not drained:
                interrupted = True
            elif collected is not None and len(collected) > 0:
                self._cache_put(cache_key, bytes(collected))

        try:
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        src.close()
        self.bus.remove(src)
        if feed_error and produced[0] == 0 and not interrupted:
            raise RuntimeError(f"edge-tts produced no audio: {feed_error[0]}")

    def _speak_file(self, text, should_stop, barge_in, voice=None, pitch=None):
        tmp = os.path.join(tempfile.gettempdir(), "yui_reply.mp3")
        # Previously asyncio.run(...) here crashed with RuntimeError
        # whenever speak() was reached from a thread with a running
        # event loop, and had no timeout.
        _run_async(
            lambda: edge_tts.Communicate(
                text, voice or self.voice,
                rate=self.rate, pitch=pitch or self.pitch, volume=self.volume,
            ).save(tmp),
            timeout=SYNTH_TIMEOUT_S,
        )
        pygame.mixer.music.load(tmp)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            if should_stop is not None and should_stop():
                pygame.mixer.music.stop()
                break
            if barge_in is not None and barge_in.hear_speech():
                pygame.mixer.music.stop()
                break
            pygame.time.wait(50)
        pygame.mixer.music.unload()
