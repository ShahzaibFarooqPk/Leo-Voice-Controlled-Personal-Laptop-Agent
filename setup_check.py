"""Check whether the Leo development environment is ready."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

REQUIRED_PYTHON = (3, 11)

PACKAGES = (
    "google.genai",
    "sounddevice",
    "numpy",
    "dotenv",
    "playwright",
    "googleapiclient",
    "google_auth_oauthlib",
    "google_auth_httplib2",
    "pycaw",
    "comtypes",
    "screen_brightness_control",
    "pyautogui",
    "mss",
    "psutil",
    "httpx",
    "webview",
    "pytest",
)

REQUIRED_ENV_KEYS = (
    "GEMINI_API_KEY",
    "GEMINI_LIVE_MODEL",
)


def check_python() -> bool:
    ok = sys.version_info[:2] == REQUIRED_PYTHON
    version = ".".join(str(part) for part in sys.version_info[:3])
    print(f"{'PASS' if ok else 'FAIL'} Python 3.11 (found {version})")
    return ok


def check_packages() -> bool:
    all_ok = True
    for package in PACKAGES:
        try:
            importlib.import_module(package)
            print(f"PASS package: {package}")
        except Exception as exc:
            all_ok = False
            print(f"FAIL package: {package} ({type(exc).__name__}: {exc})")
    return all_ok


def check_env() -> bool:
    env_path = Path(__file__).resolve().parent / ".env"
    values: dict[str, str] = {}

    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()

    all_ok = True
    for key in REQUIRED_ENV_KEYS:
        ok = bool(values.get(key))
        print(f"{'PASS' if ok else 'FAIL'} .env key: {key}")
        all_ok = all_ok and ok
    return all_ok


def check_audio_devices() -> bool:
    all_ok = True
    try:
        import sounddevice as sd

        try:
            mic = sd.query_devices(kind="input")
            print(f"PASS microphone: {mic['name']}")
        except Exception as exc:
            all_ok = False
            print(f"FAIL microphone ({type(exc).__name__}: {exc})")

        try:
            speaker = sd.query_devices(kind="output")
            print(f"PASS speaker: {speaker['name']}")
        except Exception as exc:
            all_ok = False
            print(f"FAIL speaker ({type(exc).__name__}: {exc})")
    except Exception as exc:
        all_ok = False
        print(f"FAIL audio package: sounddevice ({type(exc).__name__}: {exc})")
    return all_ok


def main() -> int:
    print("Leo setup check")
    print("=" * 40)
    checks = (
        check_python(),
        check_packages(),
        check_env(),
        check_audio_devices(),
    )
    print("=" * 40)
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())

