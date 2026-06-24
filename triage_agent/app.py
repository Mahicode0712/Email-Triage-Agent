"""Flask app — API + single-page UI."""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request

from triage_agent.config import get_settings
from triage_agent.email.gmail_client import GmailClient
from triage_agent.memory.store import ResponseMemory
from triage_agent.models import TriageResult
from triage_agent.triage.engine import TriageEngine

# In-memory cache of triaged emails for the current session
_triage_cache: dict[str, TriageResult] = {}


def create_app() -> Flask:
    settings = get_settings()
    app = Flask(__name__)
    app.config["SETTINGS"] = settings

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/api/health")
    def health():
        engine = TriageEngine(settings, ResponseMemory(settings.memory_path))
        ollama = engine.check_ollama()
        return jsonify(
            {
                "ollama": ollama,
                "model": settings.ollama_model,
                "memory": ResponseMemory(settings.memory_path).get_stats(),
            }
        )

    @app.route("/api/emails")
    def fetch_emails():
        global _triage_cache
        try:
            gmail = GmailClient(settings, send_enabled=False)
            emails = gmail.fetch_inbox(limit=settings.inbox_limit, unread_only=True)
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": f"Gmail error: {exc}"}), 500

        if not emails:
            _triage_cache.clear()
            return jsonify({"emails": [], "count": 0})

        memory = ResponseMemory(settings.memory_path)
        engine = TriageEngine(settings, memory)

        ollama = engine.check_ollama()
        if not ollama["ok"]:
            return jsonify(
                {
                    "error": "Ollama is not running. Install from https://ollama.com and run "
                    f"`ollama pull {settings.ollama_model}`",
                    "ollama": ollama,
                }
            ), 503
        if not ollama["model_ready"]:
            return jsonify(
                {
                    "error": f"Model '{settings.ollama_model}' not found. Run: ollama pull {settings.ollama_model}",
                    "ollama": ollama,
                }
            ), 503

        try:
            results = engine.triage_batch(emails)
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 503

        _triage_cache = {r.email.id: r for r in results}
        payload = [_serialize_triage(r) for r in _sort_by_urgency(results)]
        return jsonify({"emails": payload, "count": len(payload)})

    @app.route("/api/emails/<email_id>/approve", methods=["POST"])
    def approve_email(email_id: str):
        triage = _triage_cache.get(email_id)
        if not triage:
            return jsonify({"error": "Email not in cache. Refresh the inbox first."}), 404

        data = request.get_json(silent=True) or {}
        final_reply = data.get("reply", "").strip()
        original_draft = triage.draft_reply or ""

        if not final_reply:
            return jsonify({"error": "Reply body is required."}), 400

        was_edited = final_reply.strip() != original_draft.strip()

        try:
            gmail = GmailClient(settings, send_enabled=True)
            gmail.send_reply(triage.email, final_reply)
            gmail.mark_as_read(email_id)
        except Exception as exc:
            return jsonify({"error": f"Send failed: {exc}"}), 500

        memory = ResponseMemory(settings.memory_path)
        memory.record_response(
            triage.email,
            triage.category,
            original_draft,
            final_reply,
            was_edited=was_edited,
        )

        del _triage_cache[email_id]
        return jsonify({"ok": True, "sent": True, "saved_to_memory": True})

    @app.route("/api/emails/<email_id>/skip", methods=["POST"])
    def skip_email(email_id: str):
        try:
            gmail = GmailClient(settings, send_enabled=True)
            gmail.mark_as_read(email_id)
        except Exception as exc:
            return jsonify({"error": f"Failed to mark read: {exc}"}), 500

        _triage_cache.pop(email_id, None)
        return jsonify({"ok": True, "skipped": True})

    @app.route("/api/memory")
    def memory_stats():
        return jsonify(ResponseMemory(settings.memory_path).get_stats())

    return app


def _sort_by_urgency(results: list[TriageResult]) -> list[TriageResult]:
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(results, key=lambda r: order.get(r.urgency.value, 99))


def _serialize_triage(result: TriageResult) -> dict:
    return {
        "id": result.email.id,
        "thread_id": result.email.thread_id,
        "subject": result.email.subject,
        "sender": result.email.sender,
        "sender_email": result.email.sender_email,
        "date": result.email.date.isoformat(),
        "body": result.email.body_text,
        "summary": result.summary,
        "urgency": result.urgency.value,
        "urgency_reason": result.urgency_reason,
        "category": result.category.value,
        "suggested_action": result.suggested_action,
        "draft_reply": result.draft_reply,
        "has_memory": result.memory_context is not None,
    }
