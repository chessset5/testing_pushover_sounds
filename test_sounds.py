#!/usr/bin/env python3
"""Cycle through Pushover notification sounds or trigger specific ones using a .env file."""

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


def parse_bool_env(name: str, default: bool = False) -> bool:
    """Parse a boolean environment variable."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def parse_float_env(name: str, default: float) -> float:
    """Parse a float environment variable, falling back to default on invalid values."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def parse_csv_env(name: str) -> list[str]:
    """Parse a comma-separated environment variable into a cleaned list."""
    raw = os.environ.get(name)
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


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
    skip_none_default = parse_bool_env("PUSHOVER_SKIP_NONE", default=False)
    delay_default = parse_float_env("PUSHOVER_DELAY", default=4.0)
    env_sounds = parse_csv_env("PUSHOVER_SOUND")

    parser = argparse.ArgumentParser(
        description="Send a test notification for Pushover sounds."
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("PUSHOVER_API_TOKEN"),
        help="Pushover application API token (or PUSHOVER_API_TOKEN in .env).",
    )
    parser.add_argument(
        "--user",
        default=os.environ.get("PUSHOVER_USER_KEY"),
        help="Pushover user/group key (or PUSHOVER_USER_KEY in .env).",
    )
    parser.add_argument(
        "--device",
        default=os.environ.get("PUSHOVER_DEVICE"),
        help="Optional specific device name to target (or PUSHOVER_DEVICE in .env).",
    )
    parser.add_argument(
        "--sound",
        "-s",
        nargs="+",
        default=None,
        help="One or more sound keys to play instead of all sounds (or PUSHOVER_SOUND in .env).",
    )
    parser.add_argument(
        "--strict-sound",
        action="store_true",
        help="Fail if a requested sound key is not in Pushover's /1/sounds.json list.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=delay_default,
        help=f"Seconds to wait between notifications (default: {delay_default}).",
    )
    parser.add_argument(
        "--interactive",
        action=argparse.BooleanOptionalAction,
        default=interactive_default,
        help="Wait for Enter between sounds (default from PUSHOVER_INTERACTIVE in .env).",
    )
    parser.add_argument(
        "--skip-none",
        action=argparse.BooleanOptionalAction,
        default=skip_none_default,
        help="Skip the silent 'none' sound (default from PUSHOVER_SKIP_NONE in .env).",
    )
    args = parser.parse_args()

    if not args.token or not args.user:
        print(
            f"Error: Provide --token and --user, or set PUSHOVER_API_TOKEN and PUSHOVER_USER_KEY in {script_dir / '.env'}.",
            file=sys.stderr,
        )
        return 1

    requested_sounds = args.sound if args.sound is not None else env_sounds

    sounds: dict[str, str] = {}
    try:
        sounds = fetch_sounds(args.token)
    except urllib.error.HTTPError as exc:
        if not requested_sounds or args.strict_sound:
            print(
                f"HTTP error fetching sounds: {exc.code} {exc.reason}",
                file=sys.stderr,
            )
            return 1
        print(
            f"Warning: Could not fetch sounds list ({exc.code} {exc.reason}); proceeding with requested keys.",
            file=sys.stderr,
        )
    except Exception as exc:
        if not requested_sounds or args.strict_sound:
            print(f"Error fetching sounds: {exc}", file=sys.stderr)
            return 1
        print(
            f"Warning: Could not fetch sounds list ({exc}); proceeding with requested keys.",
            file=sys.stderr,
        )

    if requested_sounds:
        items: list[tuple[str, str]] = []
        for raw_key in requested_sounds:
            key = raw_key.strip()
            if not key:
                continue
            if args.skip_none and key == "none":
                continue
            if sounds and key not in sounds:
                msg = f"Unknown sound key '{key}'."
                if args.strict_sound:
                    print(f"Error: {msg}", file=sys.stderr)
                    return 1
                print(f"Warning: {msg} Sending anyway.", file=sys.stderr)
            items.append((key, sounds.get(key, key)))
    else:
        items = [
            (key, name)
            for key, name in sounds.items()
            if not (args.skip_none and key == "none")
        ]

    total = len(items)
    if total == 0:
        print("No sounds to send.")
        return 0

    print(f"Sending {total} sound(s)...\n")

    failures = 0
    for index, (sound_key, sound_name) in enumerate(items, start=1):
        print(f"[{index}/{total}] {sound_name} ({sound_key})", end="", flush=True)
        try:
            send_notification(args.token, args.user, sound_key, sound_name, args.device)
            print(" -> sent")
        except Exception as exc:
            failures += 1
            print(f" -> FAILED: {exc}")

        if index < total:
            if args.interactive:
                input("  Press Enter for next sound...")
            else:
                time.sleep(args.delay)

    print(f"\nDone. ({total - failures}/{total} sent)")
    return 1 if failures and total == 1 else 0


if __name__ == "__main__":
    raise SystemExit(main())