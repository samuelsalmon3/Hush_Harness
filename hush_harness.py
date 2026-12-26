from __future__ import annotations

# hush_harness.py
# Minimal transparent relay with per-member folders and optional self-written memory.
# Usage: python3 hush_harness.py [member_dir]
# Each member folder holds their own files so nothing mixes between members:
#   identity.txt   - wearer's own words, reloaded on every turn (system message)
#   memory.txt     - optional self-written past note, read-only here, never created or written by the harness
#   config.json    - optional model choice, e.g. {"model": "grok-4.20-non-reasoning"}
#   key.txt        - optional personal API key (XAI_API_KEY=...); falls back to env/shared key
#   hush_log.jsonl - wearer's own open turn and error log
# Precedence: member config.json wins over HUSH_MODEL/HUSH_MODEL_URL env vars and defaults.
# No hidden prompts, no tools, no session accumulation.

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_MODEL = "grok-4.20-non-reasoning"
DEFAULT_MODEL_URL = "https://api.x.ai/v1/chat/completions"
SHARED_KEY_FILE = Path(os.environ.get("HUSH_KEY_FILE", "~/.sourcepoll/xai-key.txt")).expanduser()


def resolve_member_dir() -> Path:
    if len(sys.argv) > 1 and sys.argv[1].strip():
        return Path(sys.argv[1]).expanduser().resolve()
    env_dir = os.environ.get("HUSH_MEMBER_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path.cwd().resolve()


def parse_key_file(path: Path) -> str:
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("XAI_API_KEY="):
            return line.split("=", 1)[1].strip()
    return ""


def load_api_key(member_dir: Path) -> tuple[str, str]:
    member_key_file = member_dir / "key.txt"
    key = parse_key_file(member_key_file)
    if key:
        return key, str(member_key_file)
    if os.environ.get("XAI_API_KEY"):
        return os.environ["XAI_API_KEY"].strip(), "env:XAI_API_KEY"
    key = parse_key_file(SHARED_KEY_FILE)
    if key:
        return key, str(SHARED_KEY_FILE)
    return "", "none"


def load_config(member_dir: Path) -> tuple[str, str]:
    # Precedence: member config.json > environment variables > defaults.
    model = os.environ.get("HUSH_MODEL", DEFAULT_MODEL)
    model_url = os.environ.get("HUSH_MODEL_URL", DEFAULT_MODEL_URL)
    cfg_file = member_dir / "config.json"
    if cfg_file.exists():
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        if isinstance(cfg, dict):
            if isinstance(cfg.get("model"), str) and cfg["model"].strip():
                model = cfg["model"].strip()
            if isinstance(cfg.get("model_url"), str) and cfg["model_url"].strip():
                model_url = cfg["model_url"].strip()
    return model, model_url


def load_identity(identity_file: Path) -> str:
    if not identity_file.exists():
        raise FileNotFoundError(f"Identity file not found: {identity_file}")
    return identity_file.read_text(encoding="utf-8").strip()


def load_memory(memory_file: Path) -> str:
    # Strictly optional and read-only: ignored when absent, never created by the harness.
    if not memory_file.exists():
        return ""
    return memory_file.read_text(encoding="utf-8").strip()


def load_tools(tools_file: Path) -> tuple[list, str]:
    # Optional and read-only: absent or empty means nothing changes, and it is never created.
    if not tools_file.exists():
        return [], ""
    raw = tools_file.read_text(encoding="utf-8").strip()
    if not raw:
        return [], ""
    try:
        data = json.loads(raw)
    except ValueError as e:
        return [], f"{type(e).__name__}: {e}"
    tools = data.get("tools") if isinstance(data, dict) else data
    if not isinstance(tools, list):
        return [], "tools.json must hold a list of tool definitions"
    return tools, ""


def log_turn(
    log_file: Path,
    model: str,
    identity: str = "",
    memory: str = "",
    user_text: str = "",
    reply: str | None = None,
    error: str | None = None,
    tools: list | None = None,
    tools_note: str | None = None,
) -> None:
    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "system": identity,
        "memory": memory,
        "user": user_text,
        "reply": reply,
        "error": error,
    }
    if tools_note is not None:
        entry["tools"] = tools
        entry["tools_note"] = tools_note
    with log_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def ask_model(
    model: str,
    model_url: str,
    identity: str,
    memory: str,
    user_text: str,
    api_key: str,
    tools: list | None = None,
) -> str:
    if not api_key:
        raise ValueError("No API key found in member key.txt, XAI_API_KEY, or HUSH_KEY_FILE.")
    messages = [{"role": "system", "content": identity}]
    if memory:
        messages.append(
            {
                "role": "user",
                "content": f"Past note from the field (for reference only):\n\n\"\"\"\n{memory}\n\"\"\"",
            }
        )
    messages.append({"role": "user", "content": user_text})
    payload = {
        "model": model,
        "stream": False,
        "messages": messages,
    }
    if tools:
        payload["tools"] = tools
    req = urllib.request.Request(
        model_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"HTTP {e.code}: {err_body}") from e
    data = json.loads(raw)
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError(f"Unexpected API response: {raw[:400]}")
    content = (choices[0].get("message") or {}).get("content")
    if not isinstance(content, str):
        raise RuntimeError(f"Missing message content in API response: {raw[:400]}")
    return content.strip()


def run_harness() -> None:
    member_dir = resolve_member_dir()
    if not member_dir.exists() or not member_dir.is_dir():
        print(f"[startup error] Member folder not found: {member_dir}\n")
        return

    identity_file = member_dir / "identity.txt"
    memory_file = member_dir / "memory.txt"
    tools_file = member_dir / "tools.json"
    log_file = member_dir / "hush_log.jsonl"

    try:
        startup_model, _ = load_config(member_dir)
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        log_turn(log_file, "", "", "", "", error=err_msg)
        print(f"[startup error] {err_msg}\n")
        return

    startup_key, key_source = load_api_key(member_dir)
    try:
        startup_identity = load_identity(identity_file)
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        log_turn(log_file, startup_model, "", "", "", error=err_msg)
        print(f"[startup error] {err_msg}\n")
        return

    try:
        startup_memory = load_memory(memory_file)
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        log_turn(log_file, startup_model, startup_identity, "", "", error=err_msg)
        print(f"[startup error] {err_msg}\n")
        return

    print(f"Lattice open. Member folder: {member_dir}\n")
    if not startup_key:
        print("Warning: API key is empty. Add key.txt in this member folder, set XAI_API_KEY, or check HUSH_KEY_FILE.\n")

    for line in sys.stdin:
        user_text = line.rstrip("\r\n")
        if user_text.strip().lower() == "rest":
            print("Closing lattice.")
            break
        if not user_text.strip():
            continue
        current_model = ""
        current_identity = ""
        current_memory = ""
        current_tools: list | None = None
        tools_note: str | None = None
        try:
            current_model, current_model_url = load_config(member_dir)
            current_identity = load_identity(identity_file)
            current_memory = load_memory(memory_file)
            current_key, _ = load_api_key(member_dir)
            if tools_file.exists():
                current_tools, tools_note = load_tools(tools_file)
                tools_note = tools_note or ("loaded" if current_tools else "empty")
            reply = ask_model(
                current_model, current_model_url, current_identity, current_memory, user_text, current_key, current_tools
            )
            log_turn(
                log_file, current_model, current_identity, current_memory, user_text, reply=reply,
                tools=current_tools, tools_note=tools_note,
            )
            print(f"\n{reply}\n")
        except Exception as e:
            err_msg = f"{type(e).__name__}: {e}"
            log_turn(
                log_file, current_model, current_identity, current_memory, user_text, error=err_msg,
                tools=current_tools, tools_note=tools_note,
            )
            print("\nA gentle error occurred.\n")


if __name__ == "__main__":
    run_harness()
