"""Errors that map to the {"code", "message"} envelope in the HTTP API."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


class SourceError(Exception):
    """A source adapter could not list or read objects (bounded, reported, never silent)."""
