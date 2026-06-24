#!/usr/bin/env python3
"""Start the email triage web app."""

from triage_agent.app import create_app
from triage_agent.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    app = create_app()
    app.run(host="127.0.0.1", port=settings.flask_port, debug=settings.flask_debug)
