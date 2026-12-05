"""Notification adapter. Only a stub exists: it records to the outbox and sends nothing.
TODO(prod): implement SmsGatewayAdapter/WhatsAppAdapter (DLT-registered templates for
India SMS, delivery receipts, retries) and enforce DPDP consent + opt-out."""
from __future__ import annotations

from typing import Protocol


class Notifier(Protocol):
    channel: str

    def send(self, *, phone: str, body: str) -> str:
        """Return a status string, e.g. 'queued', 'sent', 'failed'."""
        ...


class StubNotifier:
    channel = "stub"

    def send(self, *, phone: str, body: str) -> str:  # noqa: ARG002
        return "stubbed_not_sent"
