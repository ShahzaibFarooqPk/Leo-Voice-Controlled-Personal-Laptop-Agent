"""Interface shared by voice brain providers."""

from __future__ import annotations

from abc import ABC, abstractmethod


class BrainProvider(ABC):
    """Run a brain provider until it is stopped or interrupted."""

    @abstractmethod
    async def run(self) -> None:
        """Start the provider's interaction loop."""

