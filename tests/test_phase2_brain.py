"""Tests for Phase 2 brain configuration and audio/tool boundaries."""

import asyncio
from types import SimpleNamespace

import pytest

from brain import gemini_live
from brain.gemini_live import GeminiLiveBrain
from tools.screen_access import VisualToolResult
from tools.system import hotkey_virtual_key


def make_brain() -> GeminiLiveBrain:
    return GeminiLiveBrain(
        api_key="test-key",
        model="gemini-4-live",
        client=object(),
    )


def test_live_config_enables_transcription_resumption_and_only_registered_tools() -> None:
    config = make_brain()._session_config()

    assert config.response_modalities == ["AUDIO"]
    assert config.input_audio_transcription is not None
    assert config.output_audio_transcription is not None
    assert config.session_resumption is not None
    declarations = config.tools[0].function_declarations
    assert declarations
    assert all(declaration.behavior == "BLOCKING" for declaration in declarations)


def test_live_config_supports_urdu_and_roman_urdu_speech() -> None:
    config = make_brain()._session_config()

    assert "Urdu speech" in config.system_instruction
    assert "Roman Urdu" in config.system_instruction
    assert "reply naturally in Urdu" in config.system_instruction


def test_live_instructions_keep_screen_access_on_demand_and_app_scoped() -> None:
    config = make_brain()._session_config()

    assert "Do not stream or continuously capture the screen." in config.system_instruction
    assert "Never use screen viewing for VS Code." in config.system_instruction
    assert "Never read, summarize, screenshot, or transmit VS Code" in config.system_instruction


def test_missing_api_key_and_invalid_voice_mode_are_rejected() -> None:
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiLiveBrain(api_key="", model="gemini-4-live", client=object())
    with pytest.raises(ValueError, match="VOICE_MODE"):
        GeminiLiveBrain(
            api_key="test-key",
            model="gemini-4-live",
            voice_mode="unknown",
            client=object(),
        )


def test_push_to_talk_connects_before_waiting_for_the_hotkey(monkeypatch, capsys) -> None:
    brain = make_brain()
    connected = []

    async def connect_then_stop():
        connected.append(True)
        raise asyncio.CancelledError

    monkeypatch.setattr(gemini_live.sys, "platform", "win32")
    monkeypatch.setattr(brain, "_run_session", connect_then_stop)
    monkeypatch.setattr(
        gemini_live,
        "is_hotkey_pressed",
        lambda key: pytest.fail("hotkey should only be checked after connection"),
    )

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(brain.run())

    assert connected == [True]
    assert "Connecting Leo to Gemini Live" in capsys.readouterr().out


def test_hotkey_parser_accepts_supported_keys_and_rejects_invalid_name() -> None:
    assert hotkey_virtual_key("F8") == 0x77
    assert hotkey_virtual_key("space") == 0x20
    assert hotkey_virtual_key("A") == ord("A")
    with pytest.raises(ValueError):
        hotkey_virtual_key("Ctrl+Alt+X")


def test_speaker_callback_plays_queued_pcm_and_interruption_clears_audio() -> None:
    brain = make_brain()
    brain._audio_out.put(b"\x01\x00\x02\x00")
    output = bytearray(4)

    brain._on_speaker_audio(output, 2, None, None)

    assert bytes(output) == b"\x01\x00\x02\x00"
    brain._audio_out.put(b"\x03\x00")
    brain._clear_output_audio()
    assert brain._audio_out.empty()


def test_tool_calls_are_run_through_registry_and_returned_to_live_session(monkeypatch) -> None:
    brain = make_brain()
    monkeypatch.setattr("brain.gemini_live.execute_tool", lambda name, args: "Opened YouTube.")
    sent = []

    class FakeSession:
        async def send_tool_response(self, *, function_responses):
            sent.extend(function_responses)

    call = SimpleNamespace(
        function_calls=[
            SimpleNamespace(name="open_site", args={"name": "youtube"}, id="call-1"),
        ]
    )
    asyncio.run(brain._handle_tool_call(FakeSession(), call))

    assert len(sent) == 1
    assert sent[0].name == "open_site"
    assert sent[0].id == "call-1"
    assert sent[0].response == {"result": "Opened YouTube."}


def test_youtube_visual_tool_sends_one_frame_to_live_session(monkeypatch, capsys) -> None:
    brain = make_brain()
    frame = VisualToolResult("Captured one player frame.", b"jpeg-frame")
    monkeypatch.setattr(
        "brain.gemini_live.execute_tool",
        lambda *_: frame,
    )
    events = []

    class FakeSession:
        async def send_realtime_input(self, *, video):
            events.append(("video", video.data, video.mime_type))

        async def send_tool_response(self, *, function_responses):
            events.append(
                ("response", [response.response for response in function_responses])
            )

    call = SimpleNamespace(
        function_calls=[
            SimpleNamespace(name="view_youtube_player", args={}, id="call-view"),
            SimpleNamespace(
                name="view_youtube_player",
                args={},
                id="call-view-duplicate",
            ),
        ]
    )
    asyncio.run(brain._handle_tool_call(FakeSession(), call))

    assert events == [
        ("video", b"jpeg-frame", "image/jpeg"),
        (
            "response",
            [
                {"result": "Captured one player frame."},
                {"result": "Only one YouTube player frame is allowed per request."},
            ],
        ),
    ]
    assert "not saving it" in capsys.readouterr().out
