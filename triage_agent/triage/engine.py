"""Local LLM triage via Ollama — completely free, runs on your machine."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Optional

from triage_agent.config import Settings
from triage_agent.memory.store import ResponseMemory
from triage_agent.models import (
    EmailCategory,
    EmailMessage,
    TriageResult,
    UrgencyLevel,
)

TRIAGE_SYSTEM_PROMPT = """You are an email triage assistant. Analyze emails and return structured JSON only.

For each email, determine:
1. summary — 1-2 sentence summary of what the sender wants
2. urgency — one of: low, medium, high, critical
3. urgency_reason — brief explanation
4. category — one of: meeting_request, question, fyi, action_required, introduction,
   follow_up, support, invoice, newsletter, spam_like, other
5. suggested_action — what the user should do (reply, schedule, archive, delegate, etc.)
6. draft_reply — a reply draft if a response is warranted, otherwise null

Urgency guidelines:
- critical: time-sensitive deadlines within 24h, outages, angry clients, legal
- high: needs response today, blocking someone, important meeting changes
- medium: needs response this week, non-blocking requests
- low: FYI, newsletters, no response needed

When memory context is provided, match the user's tone, length, and style from past replies.
Return ONLY valid JSON with keys: summary, urgency, urgency_reason, category, suggested_action, draft_reply"""


class TriageEngine:
    def __init__(self, settings: Settings, memory: ResponseMemory) -> None:
        self.settings = settings
        self.memory = memory

    def triage_email(self, email: EmailMessage) -> TriageResult:
        category_hint = self._quick_category_hint(email)
        memory_context = self.memory.get_context_for_email(email, category_hint)
        user_prompt = self._build_prompt(email, memory_context)

        raw = self._chat(
            [
                {"role": "system", "content": TRIAGE_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            json_mode=True,
        )
        data = self._parse_json(raw)

        try:
          category = EmailCategory(data.get("category", "other"))
        except ValueError:
          category = EmailCategory.OTHER

          urgency = UrgencyLevel(data.get("urgency", "medium"))
          draft = data.get("draft_reply")

        return TriageResult(
          email=email,
          summary=data.get("summary", "Unable to summarize."),
          urgency=urgency,
          urgency_reason=data.get("urgency_reason", ""),
          category=category,
          suggested_action=data.get("suggested_action") or "Review manually",
          draft_reply=draft,
          memory_context=memory_context,
)

    def triage_batch(self, emails: list[EmailMessage]) -> list[TriageResult]:
        return [self.triage_email(email) for email in emails]

    def check_ollama(self) -> dict:
        try:
            req = urllib.request.Request(
                f"{self.settings.ollama_host.rstrip('/')}/api/tags",
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read())
            models = [m["name"] for m in data.get("models", [])]
            model_ready = any(
                self.settings.ollama_model in m for m in models
            )
            return {"ok": True, "models": models, "model_ready": model_ready}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            return {"ok": False, "error": str(exc), "models": [], "model_ready": False}

    def _chat(
        self,
        messages: list[dict],
        json_mode: bool = False,
        temperature: float = 0.3,
    ) -> str:
        payload: dict = {
            "model": self.settings.ollama_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"

        body = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{self.settings.ollama_host.rstrip('/')}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read())
        except urllib.error.URLError as exc:
            raise RuntimeError(
                "Ollama is not running. Install from https://ollama.com and run: "
                f"ollama pull {self.settings.ollama_model}"
            ) from exc

        return data.get("message", {}).get("content", "")

    @staticmethod
    def _parse_json(raw: str) -> dict:
        raw = raw.strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                return json.loads(match.group())
        return {}

    def _build_prompt(self, email: EmailMessage, memory_context: Optional[str]) -> str:
        parts = [
            f"From: {email.sender} <{email.sender_email}>",
            f"Subject: {email.subject}",
            f"Date: {email.date.isoformat()}",
            f"\nBody:\n{email.body_text[:4000]}",
        ]
        if memory_context:
            parts.append(f"\n--- Memory context ---\n{memory_context}")
        return "\n".join(parts)

    @staticmethod
    def _quick_category_hint(email: EmailMessage) -> EmailCategory:
        subject = email.subject.lower()
        body = email.body_text.lower()
        combined = f"{subject} {body}"

        if any(w in combined for w in ["unsubscribe", "newsletter", "digest"]):
            return EmailCategory.NEWSLETTER
        if any(w in combined for w in ["meeting", "calendar", "schedule", "invite"]):
            return EmailCategory.MEETING
        if any(w in combined for w in ["invoice", "payment", "receipt", "billing"]):
            return EmailCategory.INVOICE
        if "?" in body or any(w in combined for w in ["question", "wondering", "could you"]):
            return EmailCategory.QUESTION
        if any(w in combined for w in ["introduc", "nice to meet", "connecting you"]):
            return EmailCategory.INTRODUCTION
        if any(w in combined for w in ["follow up", "following up", "checking in"]):
            return EmailCategory.FOLLOW_UP
        return EmailCategory.OTHER
