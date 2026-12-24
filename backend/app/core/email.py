"""Envio de e-mail.

Provisório (T20): a rota envia direto por SMTP, que na máquina local cai no Mailpit
(http://localhost:8025). A T39 troca pelo Resend e passa o envio para o worker (AD-004).
"""

import asyncio
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage as MimeMessage
from typing import Annotated, Protocol

from fastapi import Depends, Request


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None: ...


class SmtpEmailSender:
    def __init__(self, host: str, port: int, sender: str) -> None:
        self._host = host
        self._port = port
        self._sender = sender

    async def send(self, message: EmailMessage) -> None:
        mime = MimeMessage()
        mime["From"] = self._sender
        mime["To"] = message.to
        mime["Subject"] = message.subject
        mime.set_content(message.text)
        # smtplib é síncrono: roda numa thread para não travar as outras requisições.
        await asyncio.to_thread(self._deliver, mime)

    def _deliver(self, mime: MimeMessage) -> None:
        # timeout: um servidor de e-mail fora do ar vira erro em 10 s, em vez de travar.
        with smtplib.SMTP(self._host, self._port, timeout=10) as smtp:
            smtp.send_message(mime)


def get_email_sender(request: Request) -> EmailSender:
    sender: EmailSender = request.app.state.email_sender
    return sender


EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]
