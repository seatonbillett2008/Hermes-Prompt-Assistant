# Hermes Prompt Assistant

Handy-style outside-app helper for the Hermes Desktop prompt.

Current MVP:
- watches the active prompt text via clipboard polling
- spellchecks with local `spellchecker` and/or local Ollama
- autocompletes via local Ollama
- tray menu to check clipboard prompt and inspect results

## Setup

```powershell
cd "C:\Users\Seaton-PC\Documents\Hermes Prompt Assistant"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install pystray Pillow spellchecker
python main.py
```

## Configure

Edit `config.json`:
- `ollama_url`
- `ollama_model`
- `enable_spellcheck`
- `enable_autocomplete`
- `enable_autocorrect`
- `check_interval_seconds`

## Notes

- MVP is clipboard-based, not inline composer DOM injection.
- If you want true inline red underlines, that requires a Hermes Desktop core change or a separate Electron/Tauri helper with accessibility/DOM access.
