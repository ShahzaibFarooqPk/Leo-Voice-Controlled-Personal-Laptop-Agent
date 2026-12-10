"""Persistent, visible Chrome automation for YouTube playback and controls."""

from __future__ import annotations

import atexit
import queue
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, quote_plus, urljoin, urlsplit

from config import DATA_DIR

_SEARCH_TIMEOUT_MS = 20_000
_PLAYER_TIMEOUT_MS = 20_000
_AD_SKIP_TIMEOUT_SECONDS = 60


@dataclass
class _BrowserRequest:
    operation: Literal["open", "play", "control", "skip_ad", "capture", "switch_tab"]
    value: str
    result: Future[object]
    seconds: int = 0
    volume: int = 50
    speed: float = 1.0


class YouTubePlayer:
    """Keep one visible Chrome profile alive and process playback requests on it."""

    def __init__(self) -> None:
        self._requests: queue.Queue[_BrowserRequest | None] = queue.Queue()
        self._ready = threading.Event()
        self._startup_error: Exception | None = None
        self._thread = threading.Thread(
            target=self._run_browser,
            name="leo-youtube-player",
            daemon=True,
        )
        self._thread.start()
        if not self._ready.wait(timeout=30):
            raise TimeoutError("Chrome did not start in time.")
        if self._startup_error:
            raise RuntimeError(
                "Could not start Chrome for YouTube playback. "
                f"{type(self._startup_error).__name__}: {self._startup_error}"
            ) from self._startup_error

    def play(self, query: str) -> str:
        """Search YouTube and start its first playable video result."""
        request = _BrowserRequest("play", query, Future())
        return self._submit_text(request)

    def show(self, url: str) -> str:
        """Display a YouTube homepage or search URL in the visible browser."""
        parsed_url = urlsplit(url)
        if (
            parsed_url.scheme != "https"
            or parsed_url.hostname != "www.youtube.com"
            or parsed_url.path not in {"/", "/results"}
        ):
            raise ValueError("Only YouTube homepage and search pages can be opened here.")
        request = _BrowserRequest("open", url, Future())
        return self._submit_text(request)

    def capture_video_frame(self) -> bytes:
        """Capture one in-memory frame from the current YouTube video element."""
        request = _BrowserRequest("capture", "", Future())
        result = self._submit(request)
        if not isinstance(result, bytes):
            raise RuntimeError("YouTube did not return a video frame.")
        return result

    def control(
        self,
        action: str,
        seconds: int = 10,
        volume: int = 50,
        speed: float = 1.0,
    ) -> str:
        """Control playback on the currently open YouTube video."""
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
        if action not in allowed_actions:
            raise ValueError("Unsupported YouTube playback action.")
        if action in {"switch_next_tab", "switch_previous_tab"}:
            request = _BrowserRequest("switch_tab", action, Future())
            return self._submit_text(request)
        if action == "skip_ad":
            request = _BrowserRequest(
                "skip_ad",
                action,
                Future(),
                _AD_SKIP_TIMEOUT_SECONDS,
            )
            return self._submit_text(request)
        if action in {"seek_forward", "seek_backward"} and (
            type(seconds) is not int or seconds < 1 or seconds > 600
        ):
            raise ValueError("Seek duration must be a whole number from 1 to 600 seconds.")
        if action == "set_volume" and (
            type(volume) is not int or volume < 0 or volume > 100
        ):
            raise ValueError("Volume must be a whole number from 0 to 100 percent.")
        if action == "set_speed" and (
            type(speed) not in {int, float}
            or not 0.25 <= speed <= 2
            or round(speed * 4) != speed * 4
        ):
            raise ValueError("Playback speed must be from 0.25x to 2x in 0.25x steps.")
        request = _BrowserRequest(
            "control",
            action,
            Future(),
            seconds,
            volume,
            speed,
        )
        return self._submit_text(request)

    def _submit(self, request: _BrowserRequest) -> object:
        self._requests.put(request)
        try:
            return request.result.result(timeout=60)
        except TimeoutError as exc:
            raise TimeoutError("YouTube took too long to open a result.") from exc

    def _submit_text(self, request: _BrowserRequest) -> str:
        result = self._submit(request)
        if not isinstance(result, str):
            raise RuntimeError("YouTube returned an unexpected result.")
        return result

    def close(self) -> None:
        """Close the player thread and its browser context."""
        if self._thread.is_alive():
            self._requests.put(None)
            self._thread.join(timeout=10)

    def _run_browser(self) -> None:
        try:
            from playwright.sync_api import sync_playwright

            profile_dir = DATA_DIR / "youtube-profile"
            profile_dir.mkdir(parents=True, exist_ok=True)
            with sync_playwright() as playwright:
                context = playwright.chromium.launch_persistent_context(
                    user_data_dir=str(profile_dir),
                    channel="chrome",
                    headless=False,
                )
                page = context.pages[0] if context.pages else context.new_page()
                self._ready.set()
                while True:
                    request = self._requests.get()
                    if request is None:
                        context.close()
                        return
                    try:
                        if request.operation == "open":
                            message = self._show_page(page, request.value)
                        elif request.operation == "play":
                            message = self._play_first_result(page, request.value)
                        elif request.operation == "skip_ad":
                            message = self._skip_or_wait_for_ad(page, request)
                        elif request.operation == "capture":
                            message = self._capture_video_frame(page)
                        elif request.operation == "switch_tab":
                            page, message = self._switch_youtube_tab(
                                context,
                                page,
                                request.value,
                            )
                        else:
                            message = self._control_video(
                                page,
                                request.value,
                                request.seconds,
                                request.volume,
                                request.speed,
                            )
                    except Exception as exc:
                        if request.result.done():
                            print(
                                "YouTube ad-skip wait failed: "
                                f"{type(exc).__name__}: {exc}"
                            )
                        else:
                            request.result.set_exception(exc)
                    else:
                        if not request.result.done():
                            request.result.set_result(message)
        except Exception as exc:
            self._startup_error = exc
            self._ready.set()

    @staticmethod
    def _show_page(page, url: str) -> str:
        page.goto(url, wait_until="domcontentloaded", timeout=_SEARCH_TIMEOUT_MS)
        page.bring_to_front()
        if urlsplit(url).path == "/results":
            return "Opened YouTube search results."
        return "Opened YouTube."

    @staticmethod
    def _play_first_result(page, query: str) -> str:
        search_url = (
            "https://www.youtube.com/results?search_query="
            f"{quote_plus(query.strip())}"
        )
        page.goto(search_url, wait_until="domcontentloaded", timeout=_SEARCH_TIMEOUT_MS)
        first_result = page.locator("a#video-title").first
        first_result.wait_for(state="visible", timeout=_SEARCH_TIMEOUT_MS)
        result_url = first_result.get_attribute("href")
        if not result_url:
            raise RuntimeError("YouTube did not provide a playable search result.")

        result_url = urljoin("https://www.youtube.com", result_url)
        parsed_url = urlsplit(result_url)
        if (
            parsed_url.hostname not in {"www.youtube.com", "youtube.com"}
            or parsed_url.path != "/watch"
            or not parse_qs(parsed_url.query).get("v")
        ):
            raise RuntimeError("The first YouTube result was not a regular video.")

        first_result.click(timeout=_SEARCH_TIMEOUT_MS)
        page.wait_for_url("**/watch?v=*", timeout=_SEARCH_TIMEOUT_MS)
        video = page.locator("video")
        video.wait_for(state="attached", timeout=_PLAYER_TIMEOUT_MS)
        page.wait_for_function(
            "() => { const video = document.querySelector('video'); "
            "return video && video.readyState >= 2; }",
            timeout=_PLAYER_TIMEOUT_MS,
        )
        if video.evaluate("(element) => element.paused"):
            video.click(timeout=5_000)
        page.wait_for_function(
            "() => { const video = document.querySelector('video'); "
            "return video && !video.paused; }",
            timeout=5_000,
        )
        page.bring_to_front()
        return f"Started playing the first YouTube result for {query.strip()}."

    @staticmethod
    def _skip_or_wait_for_ad(page, request: _BrowserRequest) -> str:
        YouTubePlayer._require_watch_page(page)
        page.bring_to_front()
        button = YouTubePlayer._visible_ad_skip_button(page)
        if button is not None:
            return YouTubePlayer._click_skip_and_resume(page, button)

        request.result.set_result(
            "I'm waiting up to 60 seconds for the YouTube ad skip button. "
            "I'll click it and resume the video if it appears."
        )
        result = YouTubePlayer._wait_for_ad_skip_button(
            page,
            request.seconds,
        )
        print(f"YouTube: {result}")
        return result

    @staticmethod
    def _require_watch_page(page) -> None:
        parsed_url = urlsplit(page.url)
        if (
            parsed_url.hostname not in {"www.youtube.com", "youtube.com"}
            or parsed_url.path != "/watch"
        ):
            raise RuntimeError("No YouTube video is open. Play a video first.")

    @staticmethod
    def _capture_video_frame(page) -> bytes:
        YouTubePlayer._require_watch_page(page)
        player = page.locator("#movie_player")
        if player.evaluate("(player) => player.classList.contains('ad-showing')"):
            raise RuntimeError("A YouTube ad is playing; no frame was captured.")
        video = player.locator("video").first
        video.wait_for(state="visible", timeout=_PLAYER_TIMEOUT_MS)
        return video.screenshot(type="jpeg", quality=40, timeout=5_000)

    @staticmethod
    def _switch_youtube_tab(context, current_page, action: str):
        youtube_pages = [
            page
            for page in context.pages
            if urlsplit(page.url).hostname in {"www.youtube.com", "youtube.com"}
        ]
        if len(youtube_pages) < 2:
            return current_page, "There is no other open YouTube tab."
        try:
            index = youtube_pages.index(current_page)
        except ValueError:
            index = -1
        step = 1 if action == "switch_next_tab" else -1
        page = youtube_pages[(index + step) % len(youtube_pages)]
        page.bring_to_front()
        direction = "next" if step > 0 else "previous"
        return page, f"Switched to the {direction} YouTube tab."

    @staticmethod
    def _visible_ad_skip_button(page):
        for selector in (
            "#movie_player .ytp-ad-skip-button",
            "#movie_player .ytp-skip-ad-button",
        ):
            button = page.locator(selector).first
            if button.count() and button.is_visible():
                return button
        return None

    @staticmethod
    def _wait_for_ad_skip_button(page, timeout_seconds: int) -> str:
        deadline = time.monotonic() + timeout_seconds
        while True:
            button = YouTubePlayer._visible_ad_skip_button(page)
            if button is not None:
                return YouTubePlayer._click_skip_and_resume(page, button)
            remaining_ms = round((deadline - time.monotonic()) * 1_000)
            if remaining_ms <= 0:
                return f"No skippable ad button appeared within {timeout_seconds} seconds."
            interval_ms = min(500, remaining_ms)
            page.wait_for_timeout(interval_ms)

    @staticmethod
    def _click_skip_and_resume(page, button) -> str:
        button.click(timeout=2_000)
        page.wait_for_function(
            "() => { const player = document.querySelector('#movie_player'); "
            "return player && !player.classList.contains('ad-showing'); }",
            timeout=10_000,
        )
        video = page.locator("video").first
        video.wait_for(state="attached", timeout=_PLAYER_TIMEOUT_MS)
        video.evaluate("(video) => video.play()")
        page.wait_for_function(
            "() => { const video = document.querySelector('#movie_player video'); "
            "return video && !video.paused; }",
            timeout=5_000,
        )
        page.bring_to_front()
        return "Skipped the YouTube ad and resumed the video."

    @staticmethod
    def _control_video(
        page,
        action: str,
        seconds: int,
        volume: int = 50,
        speed: float = 1.0,
    ) -> str:
        parsed_url = urlsplit(page.url)
        if action == "reload_page":
            if parsed_url.hostname not in {"www.youtube.com", "youtube.com"}:
                raise RuntimeError("No YouTube page is open.")
            page.reload(wait_until="domcontentloaded", timeout=_SEARCH_TIMEOUT_MS)
            page.bring_to_front()
            return "Reloaded the current YouTube page."
        if (
            parsed_url.hostname not in {"www.youtube.com", "youtube.com"}
            or parsed_url.path != "/watch"
        ):
            raise RuntimeError("No YouTube video is open. Play a video first.")

        page.bring_to_front()
        if action == "skip_ad":
            selectors = (
                "#movie_player .ytp-ad-skip-button",
                "#movie_player .ytp-skip-ad-button",
            )
            for selector in selectors:
                button = page.locator(selector).first
                if button.count() and button.is_visible():
                    button.click(timeout=2_000)
                    return "Skipped the YouTube ad."
            return "There is no skippable YouTube ad available right now."

        video = page.locator("video").first
        video.wait_for(state="attached", timeout=_PLAYER_TIMEOUT_MS)
        if action in {"seek_forward", "seek_backward"}:
            delta = seconds if action == "seek_forward" else -seconds
            positions = video.evaluate(
                "(video, delta) => { "
                "if (!Number.isFinite(video.duration) || video.duration <= 0) return null; "
                "const before = video.currentTime; "
                "video.currentTime = Math.min(video.duration, Math.max(0, before + delta)); "
                "return [before, video.currentTime]; "
                "}",
                delta,
            )
            if positions is None:
                raise RuntimeError("The current YouTube video has no available seek position.")
            moved = round(abs(positions[1] - positions[0]))
            if moved == 0:
                return "The video is already at that end."
            direction = "forward" if delta > 0 else "backward"
            return f"Skipped {direction} {moved} seconds."

        if action == "pause":
            paused = video.evaluate(
                "(video) => { video.pause(); return video.paused; }"
            )
            if not paused:
                raise RuntimeError("YouTube did not pause the video.")
            return "Paused the YouTube video."
        if action == "resume":
            video.evaluate("(video) => video.play()")
            page.wait_for_function(
                "() => { const video = document.querySelector('#movie_player video'); "
                "return video && !video.paused; }",
                timeout=5_000,
            )
            return "Resumed the YouTube video."

        if action in {"volume_up", "volume_down", "set_volume"}:
            current_volume = video.evaluate("(video) => video.volume")
            if action == "volume_up":
                target_volume = min(1.0, current_volume + 0.1)
            elif action == "volume_down":
                target_volume = max(0.0, current_volume - 0.1)
            else:
                target_volume = volume / 100
            actual_volume = video.evaluate(
                "(video, target) => { "
                "video.muted = false; video.volume = target; return video.volume; "
                "}",
                target_volume,
            )
            return f"Set YouTube volume to {round(actual_volume * 100)} percent."

        if action in {"speed_up", "speed_down", "set_speed"}:
            current_speed = video.evaluate("(video) => video.playbackRate")
            if action == "speed_up":
                target_speed = min(2.0, current_speed + 0.25)
            elif action == "speed_down":
                target_speed = max(0.25, current_speed - 0.25)
            else:
                target_speed = speed
            actual_speed = video.evaluate(
                "(video, target) => { video.playbackRate = target; return video.playbackRate; }",
                target_speed,
            )
            return f"Set YouTube playback speed to {actual_speed:g}x."

        if action in {"fullscreen", "exit_fullscreen"}:
            is_fullscreen = page.evaluate("() => Boolean(document.fullscreenElement)")
            should_be_fullscreen = action == "fullscreen"
            if is_fullscreen == should_be_fullscreen:
                state = "already in fullscreen" if is_fullscreen else "not in fullscreen"
                return f"The YouTube player is {state}."
            button = page.locator("button.ytp-fullscreen-button").first
            if not button.count() or not button.is_visible():
                raise RuntimeError("The YouTube fullscreen button is not available.")
            button.click(timeout=5_000)
            page.wait_for_function(
                "() => Boolean(document.fullscreenElement) === "
                f"{'true' if should_be_fullscreen else 'false'}",
                timeout=5_000,
            )
            return (
                "Entered YouTube fullscreen."
                if should_be_fullscreen
                else "Exited YouTube fullscreen."
            )

        if action in {"captions_on", "captions_off"}:
            button = page.locator("button.ytp-subtitles-button").first
            if not button.count() or not button.is_visible():
                return "Captions are not available for this YouTube video."
            captions_enabled = button.evaluate(
                "(button) => button.getAttribute('aria-pressed') === 'true' "
                "|| button.classList.contains('ytp-button-active')"
            )
            should_enable = action == "captions_on"
            if captions_enabled == should_enable:
                return "YouTube captions are already " + (
                    "on." if should_enable else "off."
                )
            button.click(timeout=5_000)
            captions_enabled = button.evaluate(
                "(button) => button.getAttribute('aria-pressed') === 'true' "
                "|| button.classList.contains('ytp-button-active')"
            )
            if captions_enabled != should_enable:
                raise RuntimeError("YouTube did not change the captions setting.")
            return "Turned YouTube captions " + ("on." if should_enable else "off.")

        if action in {"next_video", "previous_video"}:
            selector = (
                "button.ytp-next-button"
                if action == "next_video"
                else "button.ytp-prev-button"
            )
            button = page.locator(selector).first
            if not button.count() or not button.is_visible() or not button.is_enabled():
                direction = "next" if action == "next_video" else "previous"
                return f"There is no {direction} video available in the current YouTube playlist."
            button.click(timeout=5_000)
            direction = "next" if action == "next_video" else "previous"
            return f"Clicked YouTube's {direction}-video button."

        raise ValueError("Unsupported YouTube playback action.")


_PLAYER: YouTubePlayer | None = None
_PLAYER_LOCK = threading.Lock()


def get_youtube_player() -> YouTubePlayer:
    """Return the shared YouTube player, starting visible Chrome on first use."""
    global _PLAYER
    with _PLAYER_LOCK:
        if _PLAYER is None:
            _PLAYER = YouTubePlayer()
        return _PLAYER


def close_youtube_player() -> None:
    """Close the shared YouTube player during application shutdown."""
    global _PLAYER
    with _PLAYER_LOCK:
        player = _PLAYER
        _PLAYER = None
    if player is not None:
        player.close()


atexit.register(close_youtube_player)
