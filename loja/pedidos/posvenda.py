"""Pós-venda automático. Roda pelo comando `lembretes` (a cada 15 min) ou sozinho ao abrir a loja/painel.

- Lembrete de pagamento: 3 h antes da reserva vencer (uma vez por pedido, só se a cliente deixou e-mail).
- E-mail de pós-venda: X dias depois de entregue (Configuração da loja), com cupom opcional.
- Avise-me: quando a peça esgotada volta ao estoque, um e-mail para cada pedido de aviso.
"""
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Sum
from django.utils import timezone

from catalogo.models import AvisoEstoque

from . import avisos
from .models import ConfiguracaoLoja, Cupom, Pedido


def _lembrar_pagamentos(agora):
    pedidos = Pedido.objects.filter(
        status=Pedido.Status.AGUARDANDO,
        lembrete_pagamento_em__isnull=True,
        reserva_ate__gt=agora,
        reserva_ate__lte=agora + timedelta(hours=3),
        criado_em__lte=agora - timedelta(hours=1),
    ).exclude(email="")
    feitos = 0
    for pedido in pedidos:
        # Marca antes de enviar: se rodar em paralelo, ninguém recebe em dobro.
        if Pedido.objects.filter(pk=pedido.pk, lembrete_pagamento_em__isnull=True).update(lembrete_pagamento_em=agora):
            avisos.enviar_agora(pedido.email, f"Suas peças estão separadas até {timezone.localtime(pedido.reserva_ate):%H:%M}",
                                "cliente_lembrete_pagamento", avisos.contexto(pedido))
            feitos += 1
    return feitos


def _pos_venda(agora):
    config = ConfiguracaoLoja.atual()
    if not config.pos_venda_dias:
        return 0
    cupom = Cupom.objects.filter(codigo=config.cupom_pos_venda.strip().upper(), ativo=True).first() if config.cupom_pos_venda else None
    if cupom and cupom.fim and cupom.fim < agora:
        cupom = None
    pedidos = Pedido.objects.filter(
        status=Pedido.Status.ENTREGUE,
        pos_venda_em__isnull=True,
        entregue_em__lte=agora - timedelta(days=config.pos_venda_dias),
        entregue_em__gte=agora - timedelta(days=config.pos_venda_dias + 30),  # não manda para pedidos muito antigos
    ).exclude(email="")
    feitos = 0
    for pedido in pedidos:
        if Pedido.objects.filter(pk=pedido.pk, pos_venda_em__isnull=True).update(pos_venda_em=agora):
            avisos.enviar_agora(pedido.email, "Como ficaram suas peças Loja Demo?", "cliente_pos_venda",
                                {**avisos.contexto(pedido), "cupom": cupom})
            feitos += 1
    return feitos


def _avise_me(agora):
    pendentes = (
        AvisoEstoque.objects.filter(avisado_em__isnull=True, produto__visivel=True, produto__preco__isnull=False)
        .select_related("produto")
    )
    disponiveis = {}
    feitos = 0
    for aviso in pendentes:
        pid = aviso.produto_id
        if pid not in disponiveis:
            total = aviso.produto.variacoes.filter(ativa=True).aggregate(t=Sum("estoque"))["t"] or 0
            disponiveis[pid] = total > 0
        if not disponiveis[pid]:
            continue
        if AvisoEstoque.objects.filter(pk=aviso.pk, avisado_em__isnull=True).update(avisado_em=agora):
            imagem = aviso.produto.imagens.first()
            avisos.enviar_agora(
                aviso.email,
                f"Chegou de novo: {aviso.produto.nome}",
                "cliente_voltou_estoque",
                {
                    "produto": aviso.produto,
                    "link": avisos.url(f"/p/{aviso.produto.slug}"),
                    "imagem": avisos.url_midia(imagem.url_compartilhar) if imagem else "",
                    "config": ConfiguracaoLoja.atual(),
                },
            )
            feitos += 1
    return feitos


def rodar(agora=None):
    agora = agora or timezone.now()
    return {"pagamento": _lembrar_pagamentos(agora), "pos_venda": _pos_venda(agora), "avise_me": _avise_me(agora)}


def rodar_se_preciso(intervalo_segundos=300):
    if cache.add("pedidos:posvenda", True, intervalo_segundos):
        return rodar()
    return None
