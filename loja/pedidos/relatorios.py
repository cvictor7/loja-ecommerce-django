"""Relatórios do painel: quanto vendeu, de onde veio e o que mais sai. E a planilha de pedidos.

Conta como venda o pedido pago, enviado ou entregue (dinheiro que entrou).
"""
import csv
from datetime import timedelta
from decimal import Decimal

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from .models import Cupom, ItemPedido, Pedido

VENDIDOS = [Pedido.Status.PAGO, Pedido.Status.ENVIADO, Pedido.Status.ENTREGUE]
PERIODOS = {"30": ("últimos 30 dias", 30), "90": ("últimos 90 dias", 90), "365": ("últimos 12 meses", 365)}
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _periodo(request):
    chave = request.GET.get("periodo", "30")
    if chave not in PERIODOS:
        chave = "30"
    nome, dias = PERIODOS[chave]
    return chave, nome, timezone.now() - timedelta(days=dias)


def _reais(v):
    return "R$ " + f"{v or 0:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _teto_redondo(v):
    """Topo do eixo em número redondo (1, 2, 2,5 ou 5 × 10ⁿ), para as marcas ficarem limpas."""
    import math

    v = float(v or 0)
    if v <= 0:
        return 100
    base = 10 ** math.floor(math.log10(v))
    for passo in (1, 2, 2.5, 5, 10):
        if v <= passo * base:
            return passo * base
    return 10 * base


def _compacto(v):
    v = float(v or 0)
    if v >= 1000:
        return f"{v / 1000:.1f}".replace(".", ",").replace(",0", "") + " mil"
    return f"{v:.0f}"


def _meses(agora):
    """Faturamento dos últimos 12 meses, mês a mês (inclui meses sem venda)."""
    inicio = (agora.replace(day=1) - timedelta(days=330)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    por_mes = {
        (r["mes"].year, r["mes"].month): r
        for r in Pedido.objects.filter(status__in=VENDIDOS, criado_em__gte=inicio)
        .annotate(mes=TruncMonth("criado_em"))
        .values("mes")
        .annotate(total=Sum("total"), n=Count("id"))
    }
    linhas, ano, mes = [], inicio.year, inicio.month
    for _ in range(12):
        r = por_mes.get((ano, mes), {})
        linhas.append({"rotulo": f"{MESES[mes - 1]}/{str(ano)[2:]}", "mes": MESES[mes - 1], "ano": str(ano)[2:],
                       "total": r.get("total") or Decimal("0"), "n": r.get("n") or 0})
        mes += 1
        if mes > 12:
            ano, mes = ano + 1, 1
    maior = _teto_redondo(max((l["total"] for l in linhas), default=0))
    for l in linhas:
        # string com ponto: o template em pt-BR escreveria "54,3%" e o CSS ignoraria
        l["altura"] = f"{float(l['total']) / float(maior) * 100:.1f}"
        l["total_fmt"] = _reais(l["total"])
    return linhas, maior


@staff_member_required
def relatorios(request):
    chave, nome, desde = _periodo(request)
    agora = timezone.localtime()
    vendidos = Pedido.objects.filter(status__in=VENDIDOS, criado_em__gte=desde)
    resumo = vendidos.aggregate(total=Sum("total"), n=Count("id"), desconto=Sum("desconto"))
    fechados = Pedido.objects.filter(criado_em__gte=desde).count()
    n = resumo["n"] or 0

    origens = (
        vendidos.values("origem", "midia")
        .annotate(n=Count("id"), total=Sum("total"))
        .order_by("-total")
    )
    pecas = (
        ItemPedido.objects.filter(pedido__in=vendidos)
        .values("produto_nome")
        .annotate(qtd=Sum("quantidade"), total=Sum(F("quantidade") * F("preco_unitario")))
        .order_by("-qtd", "-total")[:10]
    )
    cupons = (
        Cupom.objects.filter(pedidos__in=vendidos)
        .annotate(n=Count("pedidos"), desconto_total=Sum("pedidos__desconto"), vendido=Sum("pedidos__total"))
        .order_by("-n")
    )
    meses, maior = _meses(agora)
    contexto = {
        **admin.site.each_context(request),
        "title": "Relatórios",
        "periodo": chave,
        "periodo_nome": nome,
        "periodos": [(k, v[0]) for k, v in PERIODOS.items()],
        "faturamento": _reais(resumo["total"]),
        "pedidos_pagos": n,
        "ticket": _reais((resumo["total"] or 0) / n) if n else "—",
        "conversao": f"{round(n / fechados * 100)}%" if fechados else "—",
        "fechados": fechados,
        "descontos": _reais(resumo["desconto"]),
        "origens": [
            {**o, "origem": o["origem"] or "direto / sem origem", "total_fmt": _reais(o["total"])} for o in origens
        ],
        "pecas": [{**p, "total_fmt": _reais(p["total"])} for p in pecas],
        "cupons": [{"codigo": c.codigo, "n": c.n, "desconto": _reais(c.desconto_total), "vendido": _reais(c.vendido)} for c in cupons],
        "meses": meses,
        "eixo": [_compacto(maior), _compacto(Decimal(maior) / 2), "0"],
    }
    return render(request, "admin/relatorios.html", contexto)


@staff_member_required
def exportar_pedidos(request):
    """Planilha (CSV, abre no Excel) com os pedidos do período. Tem dados pessoais: só para a equipe."""
    chave, _, desde = _periodo(request)
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = f'attachment; filename="pedidos-lojademo-{chave}dias-{timezone.localdate():%Y%m%d}.csv"'
    resposta.write("﻿")  # BOM: o Excel abre os acentos certinho
    w = csv.writer(resposta, delimiter=";")
    w.writerow([
        "pedido", "data", "status", "cliente", "whatsapp", "e-mail", "cidade", "uf", "itens",
        "subtotal", "frete", "presente", "cupom", "desconto", "total", "entrega", "pago em",
        "origem", "mídia", "campanha",
    ])
    def num(v):
        return f"{v or 0:.2f}".replace(".", ",")

    for p in Pedido.objects.filter(criado_em__gte=desde).prefetch_related("itens").order_by("-criado_em"):
        itens = " | ".join(
            f"{i.quantidade}x {i.produto_nome}" + ("" if i.variacao_nome == "Único" else f" ({i.variacao_nome})")
            for i in p.itens.all()
        )
        w.writerow([
            p.codigo, timezone.localtime(p.criado_em).strftime("%d/%m/%Y %H:%M"), p.get_status_display(), p.nome,
            p.whatsapp, p.email, p.cidade, p.uf, itens, num(p.subtotal), num(p.frete), num(p.valor_presente),
            p.cupom_codigo, num(p.desconto), num(p.total), p.entrega_nome,
            timezone.localtime(p.pago_em).strftime("%d/%m/%Y %H:%M") if p.pago_em else "",
            p.origem, p.midia, p.campanha,
        ])
    return resposta
