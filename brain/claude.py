"""Placeholder for a future Whisper, Claude API, and TTS brain provider."""

from __future__ import annotations

from brain.base import BrainProvider


class ClaudeBrain(BrainProvider):
    """Reserved provider name; Claude integration is intentionally not implemented."""

    async def run(self) -> None:
        raise NotImplementedError(
            "ClaudeBrain is a future provider and is not implemented in this phase."
        )
