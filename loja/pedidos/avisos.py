"""Avisos por e-mail.

Para a dona: pedido novo e pagamento confirmado.
Para a cliente (se deixou e-mail): pedido recebido, pagamento confirmado e pedido enviado.

Os e-mails saem só depois que o banco confirma a gravação (on_commit) e
nunca derrubam a venda: se o envio falhar, fica no log e a loja segue.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string

from .models import ConfiguracaoLoja, Pedido

log = logging.getLogger(__name__)


def _url(caminho):
    return settings.SITE_URL.rstrip("/") + caminho


url = _url


def url_midia(caminho):
    """Endereço absoluto de uma foto (no R2 já vem completo)."""
    return caminho if caminho.startswith("http") else _url(caminho)


def _enviar(para, assunto, modelo, contexto, responder_para=None):
    if not para:
        return
    contexto = {**contexto, "site": settings.SITE_URL.rstrip("/")}
    try:
        msg = EmailMultiAlternatives(
            subject=assunto,
            body=render_to_string(f"pedidos/email/{modelo}.txt", contexto),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[para] if isinstance(para, str) else para,
            reply_to=[responder_para] if responder_para else None,
        )
        msg.attach_alternative(render_to_string(f"pedidos/email/{modelo}.html", contexto), "text/html")
        msg.send(fail_silently=False)
    except Exception:  # noqa: BLE001 — aviso nunca pode quebrar a venda
        log.exception("Falha ao enviar e-mail '%s' para %s", assunto, para)


def enviar_agora(para, assunto, modelo, contexto):
    _enviar(para, assunto, modelo, contexto, responder_para=(contexto.get("config").email_avisos or None) if contexto.get("config") else None)


def contexto(pedido):
    return _contexto(pedido)


def _contexto(pedido):
    pedido = Pedido.objects.prefetch_related("itens").get(pk=pedido.pk)
    return {
        "pedido": pedido,
        "link_pedido": _url(f"/pedido/{pedido.chave}"),
        "link_painel": _url(f"/painel/pedidos/pedido/{pedido.pk}/change/"),
        "config": ConfiguracaoLoja.atual(),
    }


def _depois_de_gravar(funcao, pedido_id):
    def rodar():
        try:
            funcao(Pedido.objects.get(pk=pedido_id))
        except Exception:  # noqa: BLE001
            log.exception("Falha ao preparar aviso do pedido %s", pedido_id)

    transaction.on_commit(rodar)


# ---------- quem chama: pedidos.servicos ----------

def pedido_criado(pedido):
    _depois_de_gravar(_pedido_criado, pedido.pk)


def status_mudou(pedido):
    if pedido.status == Pedido.Status.PAGO:
        _depois_de_gravar(_pagamento_confirmado, pedido.pk)
    elif pedido.status == Pedido.Status.ENVIADO:
        _depois_de_gravar(_pedido_enviado, pedido.pk)


# ---------- os e-mails ----------

def _pedido_criado(pedido):
    ctx = _contexto(pedido)
    _enviar(ctx["config"].email_avisos, f"Pedido novo {pedido.codigo} · R$ {pedido.total}", "dona_pedido_novo", ctx,
            responder_para=pedido.email or None)
    _enviar(pedido.email, f"Recebemos seu pedido {pedido.codigo}", "cliente_pedido_recebido", ctx,
            responder_para=ctx["config"].email_avisos or None)


def _pagamento_confirmado(pedido):
    ctx = _contexto(pedido)
    _enviar(ctx["config"].email_avisos, f"Pago: {pedido.codigo} · R$ {pedido.total} · separar e enviar",
            "dona_pagamento", ctx)
    _enviar(pedido.email, f"Pagamento confirmado · pedido {pedido.codigo}", "cliente_pagamento", ctx,
            responder_para=ctx["config"].email_avisos or None)


def _pedido_enviado(pedido):
    ctx = _contexto(pedido)
    _enviar(pedido.email, f"Seu pedido {pedido.codigo} saiu para entrega", "cliente_enviado", ctx,
            responder_para=ctx["config"].email_avisos or None)
