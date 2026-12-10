"""Gmail reading, drafting, and confirmation-gated sending."""

from __future__ import annotations

import base64
import re
import webbrowser
from html.parser import HTMLParser
from email.message import EmailMessage
from email.utils import getaddresses
from typing import Any
from urllib.parse import quote

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import CREDENTIALS_DIR, DATA_DIR, env
from core.logger import run_logged_action
from core.safety import safety_gate

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
]
CREDENTIALS_FILE = CREDENTIALS_DIR / "credentials.json"
TOKEN_FILE = DATA_DIR / "gmail_token.json"
MAX_RESULTS = 20


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._ignored_tags = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._ignored_tags += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._ignored_tags:
            self._ignored_tags -= 1

    def handle_data(self, data: str) -> None:
        if not self._ignored_tags:
            self.parts.append(data)


def _gmail_service() -> Any:
    """Build an authorized Gmail client using local OAuth files."""
    if not CREDENTIALS_FILE.is_file():
        raise FileNotFoundError(
            "Gmail OAuth file is missing. Save your Desktop OAuth download as "
            "credentials/credentials.json."
        )

    credentials = None
    if TOKEN_FILE.is_file():
        credentials = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
        granted_scopes = set(credentials.scopes or [])
        if not set(SCOPES).issubset(granted_scopes):
            credentials = None

    if credentials and credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except Exception as exc:
            raise RuntimeError(
                "Gmail authorization expired. Delete data/gmail_token.json and "
                "authorize Leo again."
            ) from exc
    elif not credentials or not credentials.valid:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(CREDENTIALS_FILE),
            SCOPES,
        )
        credentials = flow.run_local_server(port=0)

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(credentials.to_json(), encoding="utf-8")
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def _headers(message: dict[str, Any]) -> dict[str, str]:
    payload = message.get("payload") or {}
    headers = payload.get("headers") or []
    return {
        str(header.get("name", "")).casefold(): str(header.get("value", ""))
        for header in headers
    }


def _decode_part_data(part: dict[str, Any]) -> str:
    encoded = (part.get("body") or {}).get("data")
    if not encoded:
        return ""
    data = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    return data.decode("utf-8", errors="replace")


def _message_body(payload: dict[str, Any]) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []

    def collect(part: dict[str, Any]) -> None:
        mime_type = part.get("mimeType")
        if mime_type == "text/plain":
            plain_parts.append(_decode_part_data(part))
        elif mime_type == "text/html":
            html_parts.append(_decode_part_data(part))
        for child in part.get("parts", []):
            collect(child)

    collect(payload)
    if plain_parts:
        return " ".join(plain_parts)
    if html_parts:
        parser = _HTMLText()
        parser.feed(" ".join(html_parts))
        return " ".join(parser.parts)
    return ""


def _read_messages(query: str, limit: int, empty_result: str) -> str:
    service = _gmail_service()
    result = service.users().messages().list(
        userId="me",
        q=query,
        maxResults=limit,
    ).execute()
    messages = result.get("messages", [])
    if not messages:
        return empty_result

    summaries = []
    for item in messages:
        message = service.users().messages().get(
            userId="me",
            id=item["id"],
            format="full",
        ).execute()
        headers = _headers(message)
        sender = headers.get("from", "unknown sender")
        subject = headers.get("subject", "no subject")
        body = _message_body(message.get("payload") or {})
        preview = body or str(message.get("snippet", ""))
        preview = re.sub(r"\s+", " ", preview).strip()
        if len(preview) > 400:
            preview = f"{preview[:397]}..."
        summary = f"From {sender}, subject {subject}."
        if preview:
            summary += f" Message: {preview}"
        summaries.append(summary)
    return f"Found {len(summaries)} email(s). " + " ".join(summaries)


def _check_limit(limit: int) -> str | None:
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_RESULTS:
        return f"Choose a result count from 1 to {MAX_RESULTS}."
    return None


def _valid_recipients(recipients: str) -> bool:
    if "\r" in recipients or "\n" in recipients:
        return False
    parsed = getaddresses([recipients])
    addresses = [address for _, address in parsed]
    return bool(addresses) and all(
        address.count("@") == 1
        and not address.startswith("@")
        and not address.endswith("@")
        and "." in address.rsplit("@", 1)[1]
        for address in addresses
    )


def open_gmail(account: str = "") -> str:
    """Open Gmail, optionally selecting an account email address."""
    args = {"account": account}

    def action() -> str:
        selected_account = account.strip() or env("DEFAULT_GMAIL")
        if not selected_account:
            return "Tell me which Gmail account to open, or set DEFAULT_GMAIL in .env."
        url = "https://mail.google.com/mail/u/0/"
        url += f"?authuser={quote(selected_account, safe='@.')}"
        opened = webbrowser.open(url, new=2)
        if not opened:
            return "I couldn't open Gmail in the browser."
        return f"Opened Gmail for {selected_account}."

    return run_logged_action("open_gmail", args, action)


def read_unread(n: int = 5) -> str:
    """Read brief metadata and snippets for the most recent unread messages."""
    args = {"n": n}

    def action() -> str:
        invalid = _check_limit(n)
        if invalid:
            return invalid
        return _read_messages("is:unread", n, "You have no unread email.")

    return run_logged_action("read_unread", args, action)


def search_mail(query: str, n: int = 5) -> str:
    """Search Gmail and return brief summaries of matching messages."""
    args = {"query": query, "n": n}

    def action() -> str:
        invalid = _check_limit(n)
        if invalid:
            return invalid
        if not query.strip():
            return "Tell me what you would like to search for in Gmail."
        return _read_messages(query.strip(), n, "No email matched that search.")

    return run_logged_action("search_mail", args, action)


def draft_mail(to: str, subject: str, body: str) -> str:
    """Create a Gmail draft without sending it."""
    args = {"to": to, "subject": subject, "body": body}

    def action() -> str:
        if not _valid_recipients(to):
            return (
                "Please provide a full recipient email address. Contact-name "
                "lookups will be available with Leo's memory feature."
            )
        if "\r" in subject or "\n" in subject:
            return "The email subject must fit on one line."

        message = EmailMessage()
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        encoded_message = encoded_message.rstrip("=")
        result = _gmail_service().users().drafts().create(
            userId="me",
            body={"message": {"raw": encoded_message}},
        ).execute()
        draft_id = result.get("id")
        if not draft_id:
            raise RuntimeError("Gmail did not return an ID for the created draft.")
        return f"Created Gmail draft {draft_id} for {to}, subject {subject}."

    return run_logged_action("draft_mail", args, action)


def send_mail(draft_id: str) -> str:
    """Stage an existing Gmail draft for explicit voice confirmation before sending."""
    args = {"draft_id": draft_id}

    def action() -> str:
        if not draft_id.strip():
            return "A Gmail draft ID is required."

        service = _gmail_service()
        draft = service.users().drafts().get(
            userId="me",
            id=draft_id.strip(),
            format="full",
        ).execute()
        message = draft.get("message") or {}
        headers = _headers(message)
        recipients = ", ".join(
            value for key in ("to", "cc", "bcc") if (value := headers.get(key))
        )
        if not recipients:
            return "That Gmail draft has no recipient, so it was not staged for sending."
        subject = headers.get("subject", "no subject")
        description = f"Send the Gmail draft to {recipients}, subject {subject}"

        def execute_send() -> str:
            send_service = _gmail_service()
            result = send_service.users().drafts().send(
                userId="me",
                body={"id": draft_id.strip()},
            ).execute()
            if not result.get("id"):
                raise RuntimeError("Gmail did not confirm that the draft was sent.")
            return f"Email sent to {recipients}, subject {subject}."

        return safety_gate.request_confirmation(
            tool="send_mail",
            args=args,
            description=description,
            execute=execute_send,
        )

    return run_logged_action("send_mail", args, action)
