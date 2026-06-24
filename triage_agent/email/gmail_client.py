"""Gmail API email client."""

from __future__ import annotations

import base64
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from triage_agent.config import Settings
from triage_agent.email.parsers import (
    decode_mime_header,
    extract_email_address,
    html_to_text,
    parse_email_date,
    trim_reply_body,
)
from triage_agent.models import EmailMessage

READ_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
SEND_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]


class GmailClient:
    def __init__(self, settings: Settings, send_enabled: bool = False) -> None:
        self.settings = settings
        scopes = SEND_SCOPES if send_enabled else READ_SCOPES
        self._service = build("gmail", "v1", credentials=self._get_credentials(scopes))

    def _get_credentials(self, scopes: list[str]) -> Credentials:
        creds: Credentials | None = None
        token_path = Path(self.settings.gmail_token_file)
        creds_path = Path(self.settings.gmail_credentials_file)

        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), scopes)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not creds_path.exists():
                    raise FileNotFoundError(
                        f"Gmail credentials not found at {creds_path}. "
                        "Download OAuth credentials from Google Cloud Console."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), scopes)
                creds = flow.run_local_server(port=0)
            token_path.write_text(creds.to_json())

        return creds

    def fetch_inbox(self, limit: int = 20, unread_only: bool = True) -> list[EmailMessage]:
        query = "is:unread in:inbox" if unread_only else "in:inbox"
        result = (
            self._service.users()
            .messages()
            .list(userId="me", q=query, maxResults=limit)
            .execute()
        )
        messages: list[EmailMessage] = []
        for ref in result.get("messages", []):
            msg = (
                self._service.users()
                .messages()
                .get(userId="me", id=ref["id"], format="full")
                .execute()
            )
            messages.append(self._parse_gmail_message(msg))
        return messages

    def get_message(self, message_id: str) -> EmailMessage:
        msg = (
            self._service.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )
        return self._parse_gmail_message(msg)

    def _parse_gmail_message(self, msg: dict) -> EmailMessage:
        headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
        sender_name, sender_email = extract_email_address(headers.get("from", ""))
        body_text, body_html = self._extract_gmail_body(msg.get("payload", {}))
        body_text = trim_reply_body(body_text or html_to_text(body_html or ""))
        label_ids = msg.get("labelIds", [])

        return EmailMessage(
            id=msg["id"],
            thread_id=msg.get("threadId"),
            subject=decode_mime_header(headers.get("subject", "(no subject)")),
            sender=sender_name or sender_email,
            sender_email=sender_email,
            recipients=[decode_mime_header(headers.get("to", ""))],
            date=parse_email_date(headers.get("date")),
            body_text=body_text,
            body_html=body_html,
            is_read="UNREAD" not in label_ids,
            labels=label_ids,
            in_reply_to=headers.get("in-reply-to"),
            references=headers.get("references", "").split(),
        )

    def _extract_gmail_body(self, payload: dict) -> tuple[str | None, str | None]:
        plain: list[str] = []
        html: list[str] = []

        def walk(part: dict) -> None:
            mime = part.get("mimeType", "")
            body = part.get("body", {})
            data = body.get("data")
            if data:
                decoded = base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
                if mime == "text/plain":
                    plain.append(decoded)
                elif mime == "text/html":
                    html.append(decoded)
            for child in part.get("parts", []):
                walk(child)

        walk(payload)
        return ("\n\n".join(plain).strip() if plain else None, html[0] if html else None)

    def mark_as_read(self, message_id: str) -> None:
        self._service.users().messages().modify(
            userId="me",
            id=message_id,
            body={"removeLabelIds": ["UNREAD"]},
        ).execute()

    def send_reply(
        self,
        original: EmailMessage,
        body: str,
        subject: Optional[str] = None,
    ) -> None:
        reply_subject = subject or (
            original.subject if original.subject.lower().startswith("re:")
            else f"Re: {original.subject}"
        )

        message = MIMEText(body)
        message["to"] = original.sender_email
        message["from"] = self.settings.user_email
        message["subject"] = reply_subject

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        send_body: dict = {"raw": raw}
        if original.thread_id:
            send_body["threadId"] = original.thread_id

        self._service.users().messages().send(userId="me", body=send_body).execute()
