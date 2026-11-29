"""Transactional HTTP API email backends for hosts blocking outbound SMTP ports."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from email.utils import parseaddr
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

DEFAULT_BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


def _format_address_object(raw_address: str) -> dict[str, str] | None:
    """Convert an RFC email string into Brevo's ``{email, optional name}`` dict."""
    name, addr = parseaddr(str(raw_address or "").strip())
    if not addr:
        return None
    entry: dict[str, str] = {"email": addr}
    if name:
        entry["name"] = name
    return entry


def _format_recipient_list(addresses: Sequence[str] | None) -> list[dict[str, str]]:
    """Convert sequence of email strings into validated Brevo address dictionaries."""
    items: list[dict[str, str]] = []
    for raw in addresses or ():
        parsed = _format_address_object(raw)
        if parsed is not None:
            items.append(parsed)
    return items


class BrevoApiEmailBackend(BaseEmailBackend):
    """Send Django emails via Brevo's HTTPS transactional API (port 443, no SMTP)."""

    def __init__(
        self,
        fail_silently: bool = False,
        *,
        api_key: str = "",
        api_url: str = DEFAULT_BREVO_API_URL,
        timeout: int = 15,
        **kwargs: object,
    ) -> None:
        # Do not forward fail_silently to BaseEmailBackend under Django 6.1 MAILERS.
        super().__init__(**kwargs)
        self.fail_silently = bool(fail_silently)
        self.api_key = str(api_key or "").strip()
        self.api_url = str(api_url or DEFAULT_BREVO_API_URL).strip()
        self.timeout = max(1, int(timeout))

    def _build_payload(self, email_message: EmailMessage) -> dict[str, object]:
        sender = _format_address_object(
            str(email_message.from_email or getattr(settings, "DEFAULT_FROM_EMAIL", ""))
        )
        if sender is None:
            raise ValueError("A valid sender email address (DEFAULT_FROM_EMAIL) is required.")

        to_list = _format_recipient_list(email_message.to)
        if not to_list:
            raise ValueError("At least one valid recipient email address is required.")

        payload: dict[str, object] = {
            "sender": sender,
            "to": to_list,
            "subject": str(email_message.subject or "(no subject)"),
        }
        cc_list = _format_recipient_list(getattr(email_message, "cc", ()))
        if cc_list:
            payload["cc"] = cc_list
        bcc_list = _format_recipient_list(getattr(email_message, "bcc", ()))
        if bcc_list:
            payload["bcc"] = bcc_list
        reply_to_list = _format_recipient_list(getattr(email_message, "reply_to", ()))
        if reply_to_list:
            payload["replyTo"] = reply_to_list[0]

        text_body = str(email_message.body or "")
        html_body = ""
        for content, mimetype in getattr(email_message, "alternatives", ()) or ():
            if mimetype == "text/html" and content:
                html_body = str(content)
                break

        if text_body:
            payload["textContent"] = text_body
        if html_body:
            payload["htmlContent"] = html_body
        if not text_body and not html_body:
            payload["textContent"] = " "
        return payload

    def _post_email(self, payload: dict[str, object]) -> int:
        parsed = urlparse(self.api_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Brevo API URL must use HTTPS.")
        if not self.api_key:
            raise ValueError("BREVO_API_KEY must be configured for BrevoApiEmailBackend.")

        raw_body = json.dumps(payload).encode("utf-8")
        request = Request(  # noqa: S310
            self.api_url,
            data=raw_body,
            method="POST",
            headers={
                "accept": "application/json",
                "content-type": "application/json",
                "api-key": self.api_key,
                "user-agent": "UnRegret/1.0",
            },
        )
        with urlopen(request, timeout=self.timeout) as response:  # noqa: S310
            return int(getattr(response, "status", 200) or 200)

    def send_messages(self, email_messages: Sequence[EmailMessage]) -> int:
        """Send each EmailMessage over Brevo HTTPS API and return count delivered."""
        if not email_messages:
            return 0

        sent_count = 0
        for message in email_messages:
            try:
                payload = self._build_payload(message)
                status_code = self._post_email(payload)
                logger.info("brevo_email_sent status=%s", status_code)
                sent_count += 1
            except HTTPError as exc:
                logger.warning("brevo_email_http_error status=%s", exc.code)
                if not self.fail_silently:
                    raise RuntimeError(f"Brevo API email failed with HTTP {exc.code}.") from exc
            except (URLError, ValueError) as exc:
                logger.warning("brevo_email_error reason=%s", type(exc).__name__)
                if not self.fail_silently:
                    raise
        return sent_count
