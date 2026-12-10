"""Tests for Gmail tools and the explicit confirmation gate."""

import asyncio
import base64
import time
from email import message_from_bytes

from brain import tool_registry
from core import logger
from core.safety import SafetyGate
from tools import gmail_tool


class FakeRequest:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class FakeGmailService:
    def __init__(self):
        self.list_queries = []
        self.created_draft = None
        self.sent_drafts = []

    def users(self):
        return self

    def messages(self):
        return self

    def drafts(self):
        return self

    def list(self, **kwargs):
        self.list_queries.append(kwargs)
        return FakeRequest({"messages": [{"id": "message-1"}]})

    def get(self, **kwargs):
        if kwargs.get("id") == "draft-123":
            return FakeRequest(
                {
                    "id": "draft-123",
                    "message": {
                        "payload": {
                            "headers": [
                                {"name": "To", "value": "ali@example.com"},
                                {"name": "Subject", "value": "Meeting"},
                            ],
                        },
                    },
                }
            )
        if kwargs.get("format") == "full":
            body = base64.urlsafe_b64encode(
                b"Meeting details for tomorrow."
            ).decode("ascii").rstrip("=")
            return FakeRequest(
                {
                    "id": kwargs["id"],
                    "snippet": "Meeting details for tomorrow.",
                    "payload": {
                        "mimeType": "text/plain",
                        "body": {"data": body},
                        "headers": [
                            {"name": "From", "value": "Ali <ali@example.com>"},
                            {"name": "To", "value": "you@example.com"},
                            {"name": "Subject", "value": "Meeting"},
                        ],
                    },
                }
            )
        return FakeRequest(
            {
                "id": kwargs["id"],
                "message": {
                    "payload": {
                        "headers": [
                            {"name": "To", "value": "ali@example.com"},
                            {"name": "Subject", "value": "Meeting"},
                        ],
                    },
                },
            }
        )

    def create(self, **kwargs):
        self.created_draft = kwargs
        return FakeRequest({"id": "draft-123"})

    def send(self, **kwargs):
        self.sent_drafts.append(kwargs)
        return FakeRequest({"id": "message-sent-1"})


def test_gmail_scopes_are_readonly_and_compose_only() -> None:
    assert gmail_tool.SCOPES == [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.compose",
    ]


def test_read_unread_uses_readonly_search_and_returns_summary(monkeypatch, tmp_path) -> None:
    service = FakeGmailService()
    monkeypatch.setattr(gmail_tool, "_gmail_service", lambda: service)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = gmail_tool.read_unread(1)

    assert service.list_queries[0]["q"] == "is:unread"
    assert result == (
        "Found 1 email(s). From Ali <ali@example.com>, subject Meeting. "
        "Message: Meeting details for tomorrow."
    )


def test_search_mail_and_invalid_limit(monkeypatch, tmp_path) -> None:
    service = FakeGmailService()
    monkeypatch.setattr(gmail_tool, "_gmail_service", lambda: service)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = gmail_tool.search_mail("from:ali@example.com", 2)

    assert service.list_queries[0]["q"] == "from:ali@example.com"
    assert result.startswith("Found 1 email(s).")
    assert gmail_tool.read_unread(21) == "Choose a result count from 1 to 20."


def test_draft_mail_creates_draft_without_sending(monkeypatch, tmp_path) -> None:
    service = FakeGmailService()
    monkeypatch.setattr(gmail_tool, "_gmail_service", lambda: service)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    result = gmail_tool.draft_mail(
        "ali@example.com",
        "Meeting",
        "Can we meet tomorrow?",
    )

    raw = service.created_draft["body"]["message"]["raw"]
    decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    message = message_from_bytes(decoded)
    assert message["To"] == "ali@example.com"
    assert message["Subject"] == "Meeting"
    assert "Can we meet tomorrow?" in message.get_payload()
    assert result.startswith("Created Gmail draft draft-123")
    assert service.sent_drafts == []


def test_send_mail_waits_for_explicit_transcription_confirmation(
    monkeypatch,
    tmp_path,
) -> None:
    service = FakeGmailService()
    gate = SafetyGate(expiry_seconds=5)
    monkeypatch.setattr(gmail_tool, "_gmail_service", lambda: service)
    monkeypatch.setattr(gmail_tool, "safety_gate", gate)
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")

    pending = gmail_tool.send_mail("draft-123")

    assert pending.startswith("Pending confirmation: Send the Gmail draft")
    assert service.sent_drafts == []
    assert "confirm_action" not in tool_registry.TOOLS

    outcome = asyncio.run(gate.process_transcription("yes"))

    assert outcome is not None
    assert outcome.status == "completed"
    assert service.sent_drafts == [{"userId": "me", "body": {"id": "draft-123"}}]


def test_cancel_and_expiry_never_execute_pending_action(monkeypatch) -> None:
    audit_events = []
    monkeypatch.setattr(
        "core.safety.log_action",
        lambda tool, args, result: audit_events.append(tool),
    )
    executions = []
    gate = SafetyGate(expiry_seconds=0.05)

    gate.request_confirmation("send_mail", {"draft_id": "draft-1"}, "Send draft", lambda: executions.append(1) or "sent")
    cancelled = asyncio.run(gate.process_transcription("cancel"))
    assert cancelled is not None and cancelled.status == "cancelled"

    gate.request_confirmation("send_mail", {"draft_id": "draft-2"}, "Send another draft", lambda: executions.append(2) or "sent")
    time.sleep(0.1)
    expired = asyncio.run(gate.process_transcription("confirm"))

    assert expired is not None and expired.status == "expired"
    assert executions == []
    assert "confirmation_cancelled" in audit_events
    assert "confirmation_expired" in audit_events
