Piper voice models go in THIS folder.

Each model is a pair of files:  <name>.onnx  and  <name>.onnx.json
Both files must be present, with exactly the names below, or the
profile quietly falls back to its edge-tts voice. You also need the
Piper engine itself:  pip install piper-tts   (or a `piper` binary
on PATH). Full instructions and background: see VOICES.md.

Download links (verified against the Hugging Face file listings):

jarvis  ->  jarvis-medium.onnx  (~61 MB, community model,
            personal/educational use only)
  https://huggingface.co/jgkawell/jarvis/resolve/main/en/en_GB/jarvis/medium/jarvis-medium.onnx
  https://huggingface.co/jgkawell/jarvis/resolve/main/en/en_GB/jarvis/medium/jarvis-medium.onnx.json
  (optional higher quality, ~109 MB: jarvis-high.onnx in
   en/en_GB/jarvis/high/ of the same repo -- rename not needed,
   but the profile looks for jarvis-medium.onnx)

friday  ->  en_US-hfc_female-medium.onnx  (~60 MB)
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx.json

mayday  ->  en_US-amy-medium.onnx  (~60 MB)
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx.json

theia_piper  ->  en_US-lessac-medium.onnx  (~60 MB)
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json

All four medium models together: ~250 MB of disk.
