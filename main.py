"""
Hermes Prompt Assistant — Handy-style outside-app helper.

MVP:
- Track active prompt text from the Hermes Desktop prompt/composer via clipboard polling.
- Run lightweight spell/grammar/autocomplete checks with local models or a local Ollama endpoint.
- Show a small clickable suggestion popup near the tray icon / cursor.
- Insert corrections/completions back into the focused text input via clipboard.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Optional


# ----------------------------
# Config
# ----------------------------
PROJECT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_DIR / "config.json"
DEFAULT_CONFIG = {
    "ollama_url": "http://localhost:11434/v1/chat/completions",
    "ollama_model": "qwen3-coder:30b",
    "check_interval_seconds": 1.2,
    "min_prompt_chars": 4,
    "max_prompt_chars": 12000,
    "enable_spellcheck": True,
    "enable_autocomplete": True,
    "enable_autocorrect": False,
    "language": "en",
    "popup_width": 520,
    "popup_height": 360,
}


# ----------------------------
# Persistence
# ----------------------------
def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            return {**DEFAULT_CONFIG, **data}
        except Exception:
            return DEFAULT_CONFIG.copy()
    return DEFAULT_CONFIG.copy()


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


# ----------------------------
# Text access
# ----------------------------
def get_clipboard_text() -> Optional[str]:
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        text = root.clipboard_get()
        root.destroy()
        return text if isinstance(text, str) else None
    except Exception:
        return None


def set_clipboard_text(text: str) -> bool:
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception:
        return False


# ----------------------------
# Local + Ollama suggestions
# ----------------------------
def build_prompt(text: str, mode: str) -> str:
    if mode == "spellcheck":
        return (
            "You are a strict spellchecker. Return only JSON: "
            '{"spelling_errors":[{"word":"...","suggestions":["..."]}]}. '
            "No extra commentary. Text:\n" + text
        )
    if mode == "autocomplete":
        return (
            "You are a completion engine. Return only JSON: "
            '{"completions":["..."]}. Provide 3 concise completions. Text:\n' + text
        )
    if mode == "rewrite":
        return (
            "You are an editor. Return only JSON: "
            '{"rewrite":"...","changed":true}. Keep tone. Text:\n' + text
        )
    return text


def call_ollama(prompt: str, config: dict) -> Optional[str]:
    try:
        import urllib.request

        payload = json.dumps(
            {
                "model": config.get("ollama_model", "qwen3-coder:30b"),
                "messages": [
                    {"role": "system", "content": "Respond with compact JSON only."},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            config.get("ollama_url", "http://localhost:11434/v1/chat/completions"),
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        return content.strip()
    except Exception:
        return None


def extract_json(text: str) -> Optional[dict]:
    try:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        return json.loads(match.group(0))
    except Exception:
        return None


def local_spellcheck(text: str) -> list[dict]:
    try:
        from spellchecker import SpellChecker

        spell = SpellChecker()
        words = re.findall(r"[A-Za-z']+", text)
        misspelled = spell.unknown(words)
        results = []
        for word in misspelled:
            suggestions = spell.candidates(word)
            results.append(
                {
                    "word": word,
                    "suggestions": list(suggestions)[:5],
                }
            )
        return results
    except Exception:
        return []


def analyze_text(text: str, config: dict) -> dict:
    errors: list[dict] = []
    completions: list[str] = []
    rewrite = ""
    changed = False

    if config.get("enable_spellcheck", True):
        ollama_text = call_ollama(build_prompt(text, "spellcheck"), config)
        parsed = extract_json(ollama_text or "") or {}
        errors = parsed.get("spelling_errors", [])
        if not errors:
            errors = local_spellcheck(text)

    if config.get("enable_autocomplete", True):
        comp_text = call_ollama(build_prompt(text, "autocomplete"), config)
        comp_parsed = extract_json(comp_text or "") or {}
        completions = comp_parsed.get("completions", [])[:3]

    if config.get("enable_autocorrect", False):
        rewrite_text = call_ollama(build_prompt(text, "rewrite"), config)
        rewrite_parsed = extract_json(rewrite_text or "") or {}
        rewrite = rewrite_parsed.get("rewrite", "")
        changed = bool(rewrite_parsed.get("changed", False))

    return {
        "chars": len(text),
        "spelling_errors": errors[:20],
        "completions": completions,
        "rewrite": rewrite if changed else "",
        "provider": config.get("ollama_model"),
    }


# ----------------------------
# Popup UI
# ----------------------------
def run_popup(text: str, config: dict, on_insert) -> None:
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception as exc:
        print(f"Popup UI unavailable: {exc}")
        return

    result = analyze_text(text, config)

    root = tk.Tk()
    root.title("Hermes Prompt Assistant")
    root.geometry(f"{config.get('popup_width', 520)}x{config.get('popup_height', 360)}")
    root.attributes("-topmost", True)

    container = ttk.Frame(root, padding=10)
    container.pack(fill=tk.BOTH, expand=True)

    ttk.Label(container, text=f"Prompt length: {result['chars']} chars").pack(
        anchor=tk.W
    )
    ttk.Label(container, text=f"Model: {result.get('provider','-')}").pack(
        anchor=tk.W, pady=(0, 8)
    )

    # Spelling errors
    if result["spelling_errors"]:
        ttk.Label(container, text="Spelling:").pack(anchor=tk.W)
        spell_frame = ttk.Frame(container)
        spell_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 8))
        for err in result["spelling_errors"][:20]:
            word = err.get("word", "")
            suggestions = err.get("suggestions", [])[:3]
            row = ttk.Frame(spell_frame)
            row.pack(fill=tk.X, pady=2)
            ttk.Label(row, text=word, foreground="#b00020").pack(side=tk.LEFT)
            if suggestions:
                for sug in suggestions:
                    btn = ttk.Button(
                        row,
                        text=sug,
                        command=lambda s=sug, w=word: on_insert(
                            text.replace(word, s, 1)
                        ),
                    )
                    btn.pack(side=tk.LEFT, padx=4)
    else:
        ttk.Label(container, text="Spelling: no issues found").pack(
            anchor=tk.W, pady=(0, 8)
        )

    # Completions
    if result["completions"]:
        ttk.Label(container, text="Completions:").pack(anchor=tk.W)
        comp_frame = ttk.Frame(container)
        comp_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 8))
        for comp in result["completions"]:
            btn = ttk.Button(
                comp_frame,
                text=comp,
                command=lambda c=comp: on_insert(text + "\n" + c),
            )
            btn.pack(fill=tk.X, pady=2)
    else:
        ttk.Label(container, text="Completions: none").pack(anchor=tk.W, pady=(0, 8))

    # Rewrite
    if result["rewrite"]:
        ttk.Label(container, text="Rewrite suggestion:").pack(anchor=tk.W)
        rewrite_frame = ttk.Frame(container)
        rewrite_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        txt = tk.Text(rewrite_frame, height=6, wrap=tk.WORD)
        txt.insert("1.0", result["rewrite"])
        txt.config(state=tk.DISABLED)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ttk.Button(
            container,
            text="Use rewrite",
            command=lambda: on_insert(result["rewrite"]),
        ).pack(anchor=tk.E)

    def on_close():
        root.destroy()

    ttk.Button(container, text="Close", command=on_close).pack(anchor=tk.E, pady=(8, 0))
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


# ----------------------------
# Tray
# ----------------------------
def run_tray(config: dict) -> None:
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception as exc:
        print(f"Tray UI unavailable: {exc}")
        return

    last_hash = ""

    def make_image(color, width=64, height=64):
        img = Image.new("RGB", (width, height), color)
        d = ImageDraw.Draw(img)
        d.rectangle([8, 8, width - 8, height - 8], outline="white", width=4)
        return img

    def do_insert(new_text: str) -> None:
        if set_clipboard_text(new_text):
            try:
                import tkinter as tk

                root = tk.Tk()
                root.withdraw()
                root.update()
                root.destroy()
            except Exception:
                pass

    def on_check(icon, item):
        nonlocal last_hash
        text = get_clipboard_text() or ""
        if len(text) < config.get("min_prompt_chars", 4):
            print(json.dumps({"status": "skipped", "reason": "too short"}))
            return
        if len(text) > config.get("max_prompt_chars", 12000):
            print(json.dumps({"status": "skipped", "reason": "too long"}))
            return
        current_hash = str(hash(text))
        if current_hash == last_hash:
            return
        last_hash = current_hash
        run_popup(text, config, on_insert)

    def on_quit(icon, item):
        icon.stop()

    icon = pystray.Icon(
        "hermes-prompt-assistant",
        make_image("#2563eb"),
        "Hermes Prompt Assistant",
        menu=pystray.Menu(
            pystray.MenuItem("Check Clipboard Prompt", on_check),
            pystray.MenuItem("Quit", on_quit),
        ),
    )
    icon.run()


# ----------------------------
# Main
# ----------------------------
def main() -> int:
    config = load_config()
    print(json.dumps({"status": "running", "config": config}, ensure_ascii=False))
    run_tray(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
