"""Regras de pagamento.

Regra de ouro: o status SEMPRE é confirmado consultando o gateway. A notificação
(webhook) só avisa "olha o pagamento X"; quem diz se foi aprovado é a API.
Assim, uma notificação falsa não consegue marcar pedido como pago.
"""
import logging
from decimal import Decimal

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from pedidos.models import Pedido
from pedidos.servicos import mudar_status

from .gateways import ErroGateway, gateway, gateway_ativo
from .models import Pagamento

log = logging.getLogger(__name__)


def link_de_pagamento(pedido, request):
    """Devolve um link de pagamento válido para o pedido, criando a cobrança se precisar."""
    gw = gateway_ativo()
    if gw is None:
        raise ErroGateway("Pagamento on-line não está ligado")
    if pedido.status != Pedido.Status.AGUARDANDO:
        raise ErroGateway(f"O pedido está {pedido.get_status_display().lower()}")

    agora = timezone.now()
    existente = (
        pedido.pagamentos.filter(gateway=gw.nome, status=Pagamento.Status.PENDENTE, valor=pedido.total)
        .exclude(url_pagamento="")
        .first()
    )
    if existente and (existente.expira_em is None or existente.expira_em > agora):
        return existente.url_pagamento

    url_retorno = request.build_absolute_uri(reverse("pagamentos:retorno", args=[pedido.chave]))
    url_webhook = request.build_absolute_uri(reverse("pagamentos:webhook", args=[gw.nome]))
    cobranca = gw.criar_cobranca(pedido, url_retorno, url_webhook)
    Pagamento.objects.create(
        pedido=pedido,
        gateway=gw.nome,
        id_externo=cobranca.id_externo,
        valor=pedido.total,
        url_pagamento=cobranca.url,
        expira_em=cobranca.expira_em,
        ultima_resposta=cobranca.resposta,
    )
    return cobranca.url


@transaction.atomic
def atualizar(nome_gateway, id_externo):
    """Consulta o gateway e aplica o resultado no pagamento e no pedido. Pode repetir sem efeito duplo."""
    situacao = gateway(nome_gateway).situacao(id_externo)
    pedido = Pedido.objects.select_for_update().filter(chave=situacao.referencia).first() if situacao.referencia else None
    if pedido is None:
        log.warning("Pagamento %s/%s sem pedido conhecido (ref=%s)", nome_gateway, id_externo, situacao.referencia)
        return None

    pagamento = (
        pedido.pagamentos.filter(gateway=nome_gateway, id_externo=situacao.id_externo).first()
        # Mercado Pago: a cobrança nasce sem id (é uma preferência); o id chega agora.
        or pedido.pagamentos.filter(gateway=nome_gateway, id_externo="").first()
        or Pagamento(pedido=pedido, gateway=nome_gateway, valor=pedido.total)
    )
    pagamento.id_externo = situacao.id_externo
    pagamento.status_gateway = situacao.status_gateway
    pagamento.metodo = situacao.metodo or pagamento.metodo
    pagamento.ultima_resposta = situacao.resposta
    if pagamento.status != Pagamento.Status.APROVADO or situacao.status == Pagamento.Status.ESTORNADO:
        pagamento.status = situacao.status

    if situacao.status == Pagamento.Status.APROVADO:
        pagamento.pago_em = pagamento.pago_em or timezone.now()
        valor_pago = situacao.resposta.get("transaction_amount") or situacao.resposta.get("value")
        if valor_pago is not None and Decimal(str(valor_pago)) < pedido.total:
            pagamento.problema = f"Valor pago (R$ {valor_pago}) menor que o total do pedido."
        elif pedido.status == Pedido.Status.AGUARDANDO:
            pagamento.save()
            mudar_status(pedido.pk, Pedido.Status.PAGO)
            return pagamento
        elif pedido.status == Pedido.Status.CANCELADO:
            pagamento.problema = "Pago depois que o pedido foi cancelado: reativar com estoque ou devolver o dinheiro."
    elif situacao.status == Pagamento.Status.ESTORNADO and pedido.status != Pedido.Status.CANCELADO:
        pagamento.problema = "Pagamento estornado/contestado: conferir o pedido."
    pagamento.save()
    return pagamento


def conferir_pendentes(pedido, intervalo_segundos=10):
    """Consulta o gateway para cobranças pendentes deste pedido (no máximo a cada 10 s).

    Rede de segurança para quando o webhook atrasa ou não chega (comum em teste)."""
    from django.core.cache import cache

    if pedido.status != Pedido.Status.AGUARDANDO:
        return
    if not cache.add(f"pagamentos:conferir:{pedido.pk}", True, intervalo_segundos):
        return
    for p in pedido.pagamentos.filter(status=Pagamento.Status.PENDENTE).exclude(id_externo=""):
        try:
            atualizar(p.gateway, p.id_externo)
        except ErroGateway:
            pass
