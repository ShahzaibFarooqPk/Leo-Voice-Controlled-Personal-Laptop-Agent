"""Tests for visible YouTube navigation without opening a real browser."""

import pytest

from tools.youtube_player import YouTubePlayer


class FakeVideo:
    def __init__(self):
        self.paused = True
        self.clicked = False
        self.current_time = 40
        self.duration = 100
        self.volume = 0.5
        self.playback_rate = 1.0

    @property
    def first(self):
        return self

    def evaluate(self, script, *args):
        if "element.paused" in script:
            return self.paused
        if "video.play()" in script:
            self.paused = False
            return None
        if "video.pause()" in script:
            self.paused = True
            return self.paused
        if "video.volume" in script:
            if args:
                self.volume = args[0]
            return self.volume
        if "video.playbackRate" in script:
            if args:
                self.playback_rate = args[0]
            return self.playback_rate
        if "video.currentTime" in script:
            delta = args[0]
            before = self.current_time
            self.current_time = min(self.duration, max(0, before + delta))
            return [before, self.current_time]
        raise AssertionError(f"Unexpected video script: {script}")

    def wait_for(self, state, timeout):
        assert state == "attached"

    def click(self, timeout):
        self.clicked = True
        self.paused = False


class FakeResult:
    def __init__(self, page, href):
        self.page = page
        self.href = href
        self.clicked = False

    @property
    def first(self):
        return self

    def wait_for(self, state, timeout):
        assert state == "visible"

    def get_attribute(self, name):
        assert name == "href"
        return self.href

    def click(self, timeout):
        self.clicked = True


class FakeAdButton:
    def __init__(self, page):
        self.page = page

    @property
    def first(self):
        return self

    def count(self):
        return int(self.page.ad_skippable)

    def is_visible(self):
        return self.page.ad_skippable

    def click(self, timeout):
        self.page.ad_skipped = True
        self.page.ad_skippable = False
        self.page.video.paused = True


class FakePlayerButton:
    def __init__(self, page, action):
        self.page = page
        self.action = action

    @property
    def first(self):
        return self

    def count(self):
        return 1

    def is_visible(self):
        return True

    def is_enabled(self):
        return True

    def evaluate(self, script):
        assert self.action == "captions"
        return self.page.captions_enabled

    def click(self, timeout):
        if self.action == "captions":
            self.page.captions_enabled = not self.page.captions_enabled
        elif self.action == "fullscreen":
            self.page.fullscreen = not self.page.fullscreen
        else:
            self.page.last_navigation = self.action


class FakePage:
    def __init__(self, href="/watch?v=track123"):
        self.url = "https://www.youtube.com/watch?v=track123"
        self.href = href
        self.video = FakeVideo()
        self.result = FakeResult(self, href)
        self.visited = []
        self.brought_to_front = False
        self.ad_skippable = False
        self.ad_skipped = False
        self.wait_count = 0
        self.fullscreen = False
        self.captions_enabled = False
        self.last_navigation = None
        self.reload_called = False

    def goto(self, url, wait_until, timeout):
        self.visited.append(url)

    def locator(self, selector):
        if selector == "a#video-title":
            return self.result
        if selector == "video":
            return self.video
        if selector.startswith("#movie_player"):
            return FakeAdButton(self)
        if selector == "button.ytp-subtitles-button":
            return FakePlayerButton(self, "captions")
        if selector == "button.ytp-fullscreen-button":
            return FakePlayerButton(self, "fullscreen")
        if selector == "button.ytp-next-button":
            return FakePlayerButton(self, "next_video")
        if selector == "button.ytp-prev-button":
            return FakePlayerButton(self, "previous_video")
        raise AssertionError(f"Unexpected selector: {selector}")

    def evaluate(self, script):
        assert "document.fullscreenElement" in script
        return self.fullscreen

    def wait_for_url(self, url, timeout):
        assert url == "**/watch?v=*"

    def wait_for_function(self, script, timeout):
        if "classList.contains('ad-showing')" in script:
            assert self.ad_skipped
        if "document.fullscreenElement" in script:
            assert self.fullscreen is ("=== true" in script)
        if "!video.paused" in script:
            assert not self.video.paused

    def wait_for_timeout(self, timeout):
        self.wait_count += 1
        self.ad_skippable = True

    def bring_to_front(self):
        self.brought_to_front = True

    def reload(self, wait_until, timeout):
        assert wait_until == "domcontentloaded"
        assert timeout == 20_000
        self.reload_called = True



class FakeVideoFrame:
    def __init__(self):
        self.screenshot_args = None

    @property
    def first(self):
        return self

    def wait_for(self, state, timeout):
        assert state == "visible"

    def screenshot(self, **kwargs):
        self.screenshot_args = kwargs
        return b"jpeg-frame"


class FakeMoviePlayer:
    def __init__(self, ad_showing=False):
        self.ad_showing = ad_showing
        self.video = FakeVideoFrame()

    def evaluate(self, script):
        assert "ad-showing" in script
        return self.ad_showing

    def locator(self, selector):
        assert selector == "video"
        return self.video


class FakeCapturePage:
    def __init__(self, ad_showing=False):
        self.url = "https://www.youtube.com/watch?v=track123"
        self.player = FakeMoviePlayer(ad_showing)

    def locator(self, selector):
        assert selector == "#movie_player"
        return self.player


def test_play_first_result_clicks_and_starts_video_in_visible_browser() -> None:
    page = FakePage()

    result = YouTubePlayer._play_first_result(page, "lo-fi music")

    assert page.visited == [
        "https://www.youtube.com/results?search_query=lo-fi+music",
    ]
    assert page.result.clicked
    assert page.video.clicked
    assert page.brought_to_front
    assert result == "Started playing the first YouTube result for lo-fi music."


def test_capture_video_frame_captures_only_the_current_youtube_video() -> None:
    page = FakeCapturePage()

    frame = YouTubePlayer._capture_video_frame(page)

    assert frame == b"jpeg-frame"
    assert page.player.video.screenshot_args == {
        "type": "jpeg",
        "quality": 40,
        "timeout": 5_000,
    }


def test_capture_video_frame_refuses_to_capture_a_youtube_ad() -> None:
    page = FakeCapturePage(ad_showing=True)

    with pytest.raises(RuntimeError, match="A YouTube ad is playing"):
        YouTubePlayer._capture_video_frame(page)


def test_reload_video_page_is_limited_to_youtube_watch_page() -> None:
    page = FakePage()

    result = YouTubePlayer._control_video(page, "reload_page", 10)

    assert page.reload_called
    assert result == "Reloaded the current YouTube page."


def test_reload_youtube_homepage_is_allowed_but_other_sites_are_not() -> None:
    page = FakePage()
    page.url = "https://www.youtube.com/results?search_query=music"
    assert YouTubePlayer._control_video(page, "reload_page", 10) == (
        "Reloaded the current YouTube page."
    )
    assert page.reload_called

    page.url = "https://example.com/"
    with pytest.raises(RuntimeError, match="No YouTube page is open"):
        YouTubePlayer._control_video(page, "reload_page", 10)


def test_switch_youtube_tab_does_not_leave_youtube_pages() -> None:
    current_page = FakePage()
    next_page = FakePage()
    unrelated_page = FakePage()
    unrelated_page.url = "https://example.com/"
    context = type(
        "FakeContext",
        (),
        {"pages": [current_page, next_page, unrelated_page]},
    )()

    selected, result = YouTubePlayer._switch_youtube_tab(
        context,
        current_page,
        "switch_next_tab",
    )

    assert selected is next_page
    assert next_page.brought_to_front
    assert result == "Switched to the next YouTube tab."


def test_play_first_result_rejects_non_youtube_targets() -> None:
    page = FakePage("https://example.com/watch?v=not-youtube")

    with pytest.raises(RuntimeError, match="not a regular video"):
        YouTubePlayer._play_first_result(page, "test")

    assert not page.result.clicked


@pytest.mark.parametrize(
    ("action", "seconds", "expected_time", "message"),
    [
        ("seek_forward", 10, 50, "Skipped forward 10 seconds."),
        ("seek_backward", 10, 30, "Skipped backward 10 seconds."),
        ("seek_forward", 5, 45, "Skipped forward 5 seconds."),
        ("seek_backward", 5, 35, "Skipped backward 5 seconds."),
    ],
)
def test_control_video_seeks_in_the_requested_direction(
    action, seconds, expected_time, message
) -> None:
    page = FakePage()

    result = YouTubePlayer._control_video(page, action, seconds)

    assert page.video.current_time == expected_time
    assert page.brought_to_front
    assert result == message


def test_control_video_skips_only_a_visible_ad_button() -> None:
    page = FakePage()

    assert YouTubePlayer._control_video(page, "skip_ad", 10) == (
        "There is no skippable YouTube ad available right now."
    )
    assert not page.ad_skipped

    page.ad_skippable = True
    assert YouTubePlayer._control_video(page, "skip_ad", 10) == "Skipped the YouTube ad."
    assert page.ad_skipped


def test_control_video_requires_a_youtube_watch_page() -> None:
    page = FakePage()
    page.url = "https://www.youtube.com/results?search_query=music"

    with pytest.raises(RuntimeError, match="Play a video first"):
        YouTubePlayer._control_video(page, "seek_forward", 10)


@pytest.mark.parametrize(
    ("action", "expected_paused", "message"),
    [
        ("pause", True, "Paused the YouTube video."),
        ("resume", False, "Resumed the YouTube video."),
    ],
)
def test_control_video_pauses_and_resumes(action, expected_paused, message) -> None:
    page = FakePage()

    assert YouTubePlayer._control_video(page, action, 10) == message
    assert page.video.paused is expected_paused


@pytest.mark.parametrize(
    ("action", "volume", "expected_volume", "message"),
    [
        ("volume_up", 50, 0.6, "Set YouTube volume to 60 percent."),
        ("volume_down", 50, 0.4, "Set YouTube volume to 40 percent."),
        ("set_volume", 35, 0.35, "Set YouTube volume to 35 percent."),
    ],
)
def test_control_video_adjusts_volume(action, volume, expected_volume, message) -> None:
    page = FakePage()

    assert YouTubePlayer._control_video(page, action, 10, volume) == message
    assert page.video.volume == pytest.approx(expected_volume)


@pytest.mark.parametrize(
    ("action", "speed", "expected_speed", "message"),
    [
        ("speed_up", 1.0, 1.25, "Set YouTube playback speed to 1.25x."),
        ("speed_down", 1.0, 0.75, "Set YouTube playback speed to 0.75x."),
        ("set_speed", 1.5, 1.5, "Set YouTube playback speed to 1.5x."),
    ],
)
def test_control_video_adjusts_playback_speed(
    action, speed, expected_speed, message
) -> None:
    page = FakePage()

    assert YouTubePlayer._control_video(page, action, 10, 50, speed) == message
    assert page.video.playback_rate == expected_speed


@pytest.mark.parametrize(
    ("action", "initial_fullscreen", "expected_fullscreen", "message"),
    [
        ("fullscreen", False, True, "Entered YouTube fullscreen."),
        ("exit_fullscreen", True, False, "Exited YouTube fullscreen."),
    ],
)
def test_control_video_toggles_fullscreen(
    action,
    initial_fullscreen,
    expected_fullscreen,
    message,
) -> None:
    page = FakePage()
    page.fullscreen = initial_fullscreen

    assert YouTubePlayer._control_video(page, action, 10) == message
    assert page.fullscreen is expected_fullscreen


@pytest.mark.parametrize(
    ("action", "initial_captions", "expected_captions", "message"),
    [
        ("captions_on", False, True, "Turned YouTube captions on."),
        ("captions_off", True, False, "Turned YouTube captions off."),
    ],
)
def test_control_video_toggles_captions(
    action,
    initial_captions,
    expected_captions,
    message,
) -> None:
    page = FakePage()
    page.captions_enabled = initial_captions

    assert YouTubePlayer._control_video(page, action, 10) == message
    assert page.captions_enabled is expected_captions


@pytest.mark.parametrize(
    ("action", "message"),
    [
        ("next_video", "Clicked YouTube's next-video button."),
        ("previous_video", "Clicked YouTube's previous-video button."),
    ],
)
def test_control_video_navigates_playlist(action, message) -> None:
    page = FakePage()

    assert YouTubePlayer._control_video(page, action, 10) == message
    assert page.last_navigation == action


def test_skip_ad_announces_wait_then_skips_and_resumes_when_button_appears() -> None:
    from concurrent.futures import Future

    from tools.youtube_player import _BrowserRequest

    page = FakePage()
    request = _BrowserRequest("skip_ad", "skip_ad", Future(), 60)

    result = YouTubePlayer._skip_or_wait_for_ad(page, request)

    assert request.result.result().startswith("I'm waiting up to 60 seconds")
    assert page.wait_count == 1
    assert page.ad_skipped
    assert not page.video.paused
    assert result == "Skipped the YouTube ad and resumed the video."


def test_skip_ad_wait_times_out_when_no_button_appears() -> None:
    result = YouTubePlayer._wait_for_ad_skip_button(FakePage(), 0)

    assert result == "No skippable ad button appeared within 0 seconds."
