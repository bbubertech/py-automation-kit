"""Ways to tell a person that something changed or broke."""

from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage
from typing import Protocol

import httpx


class Alerter(Protocol):
    async def send(self, subject: str, body: str) -> None: ...


class WebhookAlerter:
    """Posts JSON to a chat webhook (Slack, Discord, Teams and most others accept this shape)."""

    def __init__(self, url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.url = url
        self._transport = transport

    async def send(self, subject: str, body: str) -> None:
        async with httpx.AsyncClient(timeout=10, transport=self._transport) as client:
            response = await client.post(self.url, json={"text": f"*{subject}*\n{body}"})
            response.raise_for_status()


class SmtpAlerter:
    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        recipients: list[str],
        *,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.sender = sender
        self.recipients = recipients
        self.username = username
        self.password = password

    async def send(self, subject: str, body: str) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.sender
        message["To"] = ", ".join(self.recipients)
        message.set_content(body)
        await asyncio.to_thread(self._deliver, message)

    def _deliver(self, message: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=15) as smtp:
            smtp.starttls()
            if self.username and self.password:
                smtp.login(self.username, self.password)
            smtp.send_message(message)
