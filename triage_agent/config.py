"""Application configuration."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gmail_credentials_file: str = "credentials.json"
    gmail_token_file: str = "token.json"
    user_email: str = ""

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    inbox_limit: int = 20
    memory_file: str = "memory/patterns.json"
    flask_port: int = 5000
    flask_debug: bool = True

    @property
    def memory_path(self) -> Path:
        return Path(self.memory_file)


def get_settings() -> Settings:
    return Settings()
