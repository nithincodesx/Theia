# PyInstaller spec for the Theia client (packaging v1).
# Built by .github/workflows/build-installer.yml on a Windows runner.
# Entry point is main.py (the assistant core). The local web console
# (server.py + web/) is not the entry point yet; web/ ships as data so
# a later launcher can serve it without repackaging.
from PyInstaller.utils.hooks import collect_all

datas = [
    ("web", "web"),
    ("waifu_config.json", "."),
]
binaries = []
hiddenimports = []

# Native/heavy packages whose data files and submodules PyInstaller's
# static analysis routinely misses.
for pkg in ("ctranslate2", "faster_whisper", "tokenizers",
            "sounddevice", "webrtcvad", "edge_tts",
            "livekit", "livekit_agents", "aiohttp"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

hiddenimports += [
    "scipy.special._cdflib",
    "noisereduce",
    "pygetwindow",
    "pycaw",
    "pygame",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "PIL.ImageQt"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Theia",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Theia",
)
