#!/usr/bin/env python3
"""Cycle through all available Pushover notification sounds using a .env file."""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SOUNDS_URL = "https://api.pushover.net/1/sounds.json"
MESSAGES_URL = "https://api.pushover.net/1/messages.json"


def parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_dotenv(env_path: Path, override: bool = False) -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ."""
    if not env_path.is_file():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = (
                    value.replace("\\n", "\n")
                    .replace("\\r", "\r")
                    .replace("\\t", "\t")
                    .replace('\\"', '"')
                    .replace("\\\\", "\\")
                )
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()

        if override or key not in os.environ:
            os.environ[key] = value


def fetch_sounds(api_token: str) -> dict[str, str]:
    """Fetch the mapping of sound keys to display names from Pushover."""
    params = urllib.parse.urlencode({"token": api_token})
    url = f"{SOUNDS_URL}?{params}"
    with urllib.request.urlopen(url, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
    if data.get("status") != 1:
        raise RuntimeError(f"Failed to fetch sounds: {data}")
    return data["sounds"]


def send_notification(
    api_token: str,
    user_key: str,
    sound_key: str,
    sound_name: str,
    device: str | None = None,
) -> None:
    """Send a single Pushover notification using the specified sound."""
    payload = {
        "token": api_token,
        "user": user_key,
        "title": f"Sound: {sound_name}",
        "message": f"Key: {sound_key}",
        "sound": sound_key,
    }
    if device:
        payload["device"] = device

    encoded = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(MESSAGES_URL, data=encoded, method="POST")
    with urllib.request.urlopen(req, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
    if data.get("status") != 1:
        raise RuntimeError(f"Failed to send '{sound_key}': {data}")


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    load_dotenv(script_dir / ".env")
    interactive_default = parse_bool_env("PUSHOVER_INTERACTIVE", default=False)

    parser = argparse.ArgumentParser(
        description="Send a test notification for every Pushover sound."
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("PUSHOVER_API_TOKEN"),
        help="Pushover application API token (or set PUSHOVER_API_TOKEN in .env).",
    )
    parser.add_argument(
        "--user",
        default=os.environ.get("PUSHOVER_USER_KEY"),
        help="Pushover user/group key (or set PUSHOVER_USER_KEY in .env).",
    )
    parser.add_argument(
        "--device",
        default=os.environ.get("PUSHOVER_DEVICE"),
        help="Optional specific device name to target.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=4.0,
        help="Seconds to wait between notifications (default: 4.0).",
    )
    parser.add_argument(
        "--interactive",
        action=argparse.BooleanOptionalAction,
        default=interactive_default,
        help="Wait for Enter between sounds (default from PUSHOVER_INTERACTIVE in .env).",
    )
    parser.add_argument(
        "--skip-none",
        action="store_true",
        help="Skip the silent 'none' sound.",
    )
    args = parser.parse_args()

    if not args.token or not args.user:
        print(
            f"Error: Provide --token and --user, or set PUSHOVER_API_TOKEN and PUSHOVER_USER_KEY in {script_dir / '.env'}.",
            file=sys.stderr,
        )
        return 1

    try:
        sounds = fetch_sounds(args.token)
    except urllib.error.HTTPError as exc:
        print(f"HTTP error fetching sounds: {exc.code} {exc.reason}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error fetching sounds: {exc}", file=sys.stderr)
        return 1

    items = [
        (key, name)
        for key, name in sounds.items()
        if not (args.skip_none and key == "none")
    ]
    total = len(items)
    print(f"Found {total} sounds.\n")

    for index, (sound_key, sound_name) in enumerate(items, start=1):
        print(f"[{index}/{total}] {sound_name} ({sound_key})", end="", flush=True)
        try:
            send_notification(args.token, args.user, sound_key, sound_name, args.device)
            print(" -> sent")
        except Exception as exc:
            print(f" -> FAILED: {exc}")

        if index < total:
            if args.interactive:
                input("  Press Enter for next sound...")
            else:
                time.sleep(args.delay)

    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
