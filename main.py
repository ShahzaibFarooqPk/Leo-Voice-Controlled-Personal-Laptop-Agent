"""Leo voice-agent entry point."""

import asyncio

from brain.gemini_live import GeminiLiveBrain
from config import env


def main() -> int:
    """Start Leo and report startup or runtime errors clearly."""
    try:
        brain = GeminiLiveBrain(
            api_key=env("GEMINI_API_KEY"),
            model=env("GEMINI_LIVE_MODEL"),
            voice_mode=env("VOICE_MODE", "push_to_talk").casefold(),
            push_to_talk_key=env("PUSH_TO_TALK_KEY", "F8"),
        )
        asyncio.run(brain.run())
    except KeyboardInterrupt:
        print("\nLeo stopped.")
    except Exception as exc:
        print(f"Leo could not start: {type(exc).__name__}: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
