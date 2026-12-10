"""Code-enforced confirmation gate for actions that send or change data."""

from __future__ import annotations

import asyncio
import re
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable

from core.logger import log_action

_CONFIRM_PHRASES = {
    "confirm",
    "i confirm",
    "yes",
    "yes confirm",
    "yes send it",
    "confirm send",
}
_CANCEL_PHRASES = {
    "cancel",
    "cancel action",
    "cancel it",
    "do not send",
    "don t send",
    "no",
}


@dataclass
class _PendingAction:
    action_id: str
    tool: str
    args: dict[str, object]
    description: str
    execute: Callable[[], str]
    created_at: float
    timer: threading.Timer | None = None


@dataclass(frozen=True)
class ConfirmationOutcome:
    """Outcome of a user-transcribed confirmation or cancellation."""

    status: str
    message: str


class SafetyGate:
    """Hold one dangerous action until explicit, timely user confirmation."""

    def __init__(self, expiry_seconds: float = 60.0) -> None:
        if expiry_seconds <= 0:
            raise ValueError("Confirmation expiry must be greater than zero.")
        self.expiry_seconds = expiry_seconds
        self._lock = threading.Lock()
        self._pending: _PendingAction | None = None
        self._last_expired: _PendingAction | None = None

    def request_confirmation(
        self,
        tool: str,
        args: dict[str, object],
        description: str,
        execute: Callable[[], str],
    ) -> str:
        """Store an action without executing it and return its confirmation prompt."""
        self.expire_if_due()
        action_id = uuid.uuid4().hex[:8]
        pending = _PendingAction(
            action_id=action_id,
            tool=tool,
            args=args,
            description=description,
            execute=execute,
            created_at=time.monotonic(),
        )
        prompt = (
            f"Pending confirmation: {description}. Say 'confirm' to proceed "
            "or 'cancel' to stop."
        )
        with self._lock:
            if self._pending is not None:
                return "Another action is already awaiting confirmation. Confirm or cancel it first."
            self._last_expired = None
            self._pending = pending

        try:
            log_action(
                "confirmation_pending",
                {"action_id": action_id, "tool": tool, **args},
                prompt,
            )
        except Exception as exc:
            with self._lock:
                if self._pending is pending:
                    self._pending = None
            return (
                "I could not record the confirmation request, so the action "
                f"was not started ({type(exc).__name__}: {exc})."
            )

        timer = threading.Timer(
            self.expiry_seconds,
            self._expire_action,
            args=(action_id,),
        )
        timer.daemon = True
        with self._lock:
            if self._pending is pending:
                pending.timer = timer
                timer.start()
        return prompt

    async def process_transcription(
        self,
        transcription: str,
    ) -> ConfirmationOutcome | None:
        """Apply an explicit yes/cancel phrase from user input transcription only."""
        phrase = re.sub(r"[^a-z0-9]+", " ", transcription.casefold()).strip()
        phrase = " ".join(phrase.split())
        if phrase not in _CONFIRM_PHRASES and phrase not in _CANCEL_PHRASES:
            self.expire_if_due()
            return None

        expired = self.expire_if_due()
        if expired:
            return ConfirmationOutcome(
                "expired",
                "That confirmation expired. No action was taken.",
            )

        with self._lock:
            pending = self._pending
            if pending is None:
                pending = self._last_expired
                self._last_expired = None
                if pending is not None:
                    return ConfirmationOutcome(
                        "expired",
                        "That confirmation expired. No action was taken.",
                    )
                return None
            self._pending = None
            if pending.timer:
                pending.timer.cancel()

        if phrase in _CANCEL_PHRASES:
            message = f"Cancelled: {pending.description}."
            self._write_outcome(pending, "confirmation_cancelled", message)
            return ConfirmationOutcome("cancelled", message)

        try:
            message = await asyncio.to_thread(pending.execute)
        except Exception as exc:
            message = f"The confirmed action failed: {type(exc).__name__}: {exc}"
            status = "failed"
        else:
            status = "completed"
        self._write_outcome(pending, "confirmation_completed", message)
        return ConfirmationOutcome(status, message)

    def expire_if_due(self) -> bool:
        """Expire an overdue action; return true when one expired now."""
        with self._lock:
            pending = self._pending
            if pending is None or time.monotonic() - pending.created_at < self.expiry_seconds:
                return False
            self._pending = None
            self._last_expired = pending
            if pending.timer:
                pending.timer.cancel()
        message = f"Expired confirmation for {pending.description}; no action was taken."
        self._write_outcome(pending, "confirmation_expired", message)
        return True

    def _expire_action(self, action_id: str) -> None:
        with self._lock:
            pending = self._pending
            if pending is None or pending.action_id != action_id:
                return
            self._pending = None
            self._last_expired = pending
        message = f"Expired confirmation for {pending.description}; no action was taken."
        self._write_outcome(pending, "confirmation_expired", message)

    @staticmethod
    def _write_outcome(
        pending: _PendingAction,
        event: str,
        message: str,
    ) -> None:
        try:
            log_action(
                event,
                {
                    "action_id": pending.action_id,
                    "tool": pending.tool,
                    **pending.args,
                },
                message,
            )
        except Exception as exc:
            print(f"Safety audit log could not be written: {type(exc).__name__}: {exc}")


safety_gate = SafetyGate()
