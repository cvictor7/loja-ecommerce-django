"""Envio de e-mail pela API HTTP do Resend (resend.com).

Por que API e não SMTP: o plano grátis do Render bloqueia as portas de SMTP.
Com RESEND_API_KEY no ambiente, o Django usa este backend sozinho.
"""
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

log = logging.getLogger(__name__)


class ResendBackend(BaseEmailBackend):
    url = "https://api.resend.com/emails"

    def send_messages(self, mensagens):
        enviados = 0
        for msg in mensagens:
            corpo = {
                "from": msg.from_email or settings.DEFAULT_FROM_EMAIL,
                "to": list(msg.to),
                "subject": msg.subject,
                "text": msg.body,
            }
            for conteudo, tipo in getattr(msg, "alternatives", []):
                if tipo == "text/html":
                    corpo["html"] = conteudo
            if msg.reply_to:
                corpo["reply_to"] = list(msg.reply_to)
            if msg.cc:
                corpo["cc"] = list(msg.cc)
            if msg.bcc:
                corpo["bcc"] = list(msg.bcc)
            req = urllib.request.Request(
                self.url,
                data=json.dumps(corpo).encode("utf-8"),
                method="POST",
                headers={
                    "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                    "Content-Type": "application/json",
                    "User-Agent": "LojaDemo/1.0",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=8) as resposta:
                    resposta.read()
                enviados += 1
            except (urllib.error.URLError, TimeoutError) as erro:
                log.warning("Resend falhou para %s: %s", msg.to, erro)
                if not self.fail_silently:
                    raise
        return enviados
