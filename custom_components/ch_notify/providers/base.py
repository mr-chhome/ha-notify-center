"""Shared provider interface."""

from __future__ import annotations

from typing import Protocol


class NotificationProvider(Protocol):
    """Common interface implemented by all outbound notification providers."""

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Send a notification message."""
