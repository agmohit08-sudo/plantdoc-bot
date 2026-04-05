"""
session_manager.py
In-memory session store that tracks each WhatsApp user's conversation state.

State machine per user:
  idle          → waiting for photos or commands
  awaiting_city → bot asked the user for their city, waiting for reply
"""

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class UserSession:
    # List of WhatsApp media IDs collected so far (max 3)
    images: list[str] = field(default_factory=list)
    # User's city (persists across plant checks)
    city: str | None = None
    # Current state in the conversation flow
    state: Literal["idle", "awaiting_city"] = "idle"


class SessionManager:
    def __init__(self):
        self._sessions: dict[str, UserSession] = {}

    def get(self, phone: str) -> UserSession:
        """Return the session for a phone number, creating one if needed."""
        if phone not in self._sessions:
            self._sessions[phone] = UserSession()
        return self._sessions[phone]

    def reset_images(self, phone: str) -> None:
        """Clear collected images (after analysis) but keep city."""
        session = self.get(phone)
        session.images = []
        session.state = "idle"

    def full_reset(self, phone: str) -> None:
        """Full reset — clear everything including city."""
        self._sessions[phone] = UserSession()
