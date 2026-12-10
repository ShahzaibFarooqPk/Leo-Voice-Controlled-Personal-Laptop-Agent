"""Types for one-shot visual tool results."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VisualToolResult:
    """A speakable result paired with an in-memory image for Gemini Live."""

    text: str
    image_data: bytes
    mime_type: str = "image/jpeg"
