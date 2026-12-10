"""Open websites and search queries in the default browser."""

from __future__ import annotations

import webbrowser
from urllib.parse import quote_plus, urlsplit

from core.logger import run_logged_action
from tools.screen_access import VisualToolResult
from tools.youtube_player import get_youtube_player

SITES: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "linkedin": "https://www.linkedin.com",
    "fiverr": "https://www.fiverr.com",
    "claude": "https://claude.ai",
    "google": "https://www.google.com",
}


def _open(url: str) -> str:
    opened = webbrowser.open(url, new=2)
    return f"Opened {url}." if opened else f"I couldn't open {url} in the browser."


def open_url(url: str) -> str:
    """Open an HTTP or HTTPS URL in the default browser."""
    args = {"url": url}

    def action() -> str:
        candidate = url.strip()
        original_scheme = urlsplit(candidate).scheme.casefold()
        if original_scheme and (
            original_scheme not in {"http", "https"} or "://" not in candidate
        ):
            return "Please provide a valid HTTP or HTTPS website address."
        if "://" not in candidate:
            candidate = f"https://{candidate}"
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return "Please provide a valid HTTP or HTTPS website address."
        if parsed.username or parsed.password:
            return "Website addresses containing embedded credentials are not allowed."
        return _open(candidate)

    return run_logged_action("open_url", args, action)


def google_search(query: str) -> str:
    """Search Google for the supplied query."""
    args = {"query": query}

    def action() -> str:
        if not query.strip():
            return "Tell me what you would like to search for."
        return _open(f"https://www.google.com/search?q={quote_plus(query.strip())}")

    return run_logged_action("google_search", args, action)


def youtube_search(query: str) -> str:
    """Search YouTube for the supplied query."""
    args = {"query": query}

    def action() -> str:
        if not query.strip():
            return "Tell me what you would like to find on YouTube."
        url = f"https://www.youtube.com/results?search_query={quote_plus(query.strip())}"
        return get_youtube_player().show(url)

    return run_logged_action("youtube_search", args, action)


def play_youtube(query: str) -> str:
    """Start the first YouTube video result in a visible Chrome window."""
    args = {"query": query}

    def action() -> str:
        if not query.strip():
            return "Tell me which song or video you want to play."
        return get_youtube_player().play(query)

    return run_logged_action("play_youtube", args, action)


def view_youtube_player() -> str | VisualToolResult:
    """Send one current YouTube video frame to Gemini without saving it."""
    frame: bytes | None = None

    def action() -> str:
        nonlocal frame
        frame = get_youtube_player().capture_video_frame()
        return "Captured one frame from the current YouTube video player."

    result = run_logged_action("view_youtube_player", {}, action)
    if frame is None:
        return result
    return VisualToolResult(result, frame)


def control_youtube(
    action: str,
    seconds: int = 10,
    volume: int = 50,
    speed: float = 1.0,
) -> str:
    """Control playback, sound, captions, and navigation in the current YouTube video."""
    args = {
        "action": action,
        "seconds": seconds,
        "volume": volume,
        "speed": speed,
    }
    allowed_actions = {
        "skip_ad",
        "reload_page",
        "switch_next_tab",
        "switch_previous_tab",
        "seek_forward",
        "seek_backward",
        "pause",
        "resume",
        "volume_up",
        "volume_down",
        "set_volume",
        "fullscreen",
        "exit_fullscreen",
        "captions_on",
        "captions_off",
        "speed_up",
        "speed_down",
        "set_speed",
        "next_video",
        "previous_video",
    }

    def run_control() -> str:
        if action not in allowed_actions:
            return "That YouTube player action is not supported."
        if action in {"seek_forward", "seek_backward"} and (
            type(seconds) is not int or seconds < 1 or seconds > 600
        ):
            return "Seek duration must be a whole number from 1 to 600 seconds."
        if action == "set_volume" and (
            type(volume) is not int or volume < 0 or volume > 100
        ):
            return "Volume must be a whole number from 0 to 100 percent."
        if action == "set_speed" and (
            type(speed) not in {int, float}
            or not 0.25 <= speed <= 2
            or round(speed * 4) != speed * 4
        ):
            return "Playback speed must be from 0.25x to 2x in 0.25x steps."
        return get_youtube_player().control(action, seconds, volume, speed)

    return run_logged_action("control_youtube", args, run_control)


def open_site(name: str) -> str:
    """Open a supported known website by name."""
    args = {"name": name}

    def action() -> str:
        site = SITES.get(name.strip().casefold())
        if site is None:
            return f"I don't recognize that website. Supported sites are: {', '.join(SITES)}."
        if name.strip().casefold() == "youtube":
            return get_youtube_player().show(site)
        return _open(site)

    return run_logged_action("open_site", args, action)
