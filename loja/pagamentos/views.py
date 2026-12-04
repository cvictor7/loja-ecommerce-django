import logging

from django.http import HttpResponse, HttpResponseNotFound
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from config.seguranca import limite

from pedidos.models import ConfiguracaoLoja, Pedido
from pedidos.servicos import link_whatsapp_loja

from . import servicos
from .gateways import GATEWAYS, ErroGateway, gateway, gateway_ativo

log = logging.getLogger(__name__)


@require_GET
@limite("pagar", 15, 600)
def pagar(request, chave):
    """GET /pedido/<chave>/pagar → cria (ou reaproveita) a cobrança e manda para o gateway."""
    pedido = get_object_or_404(Pedido, chave=chave)
    try:
        return redirect(servicos.link_de_pagamento(pedido, request))
    except ErroGateway as erro:
        log.warning("Não deu para gerar pagamento de %s: %s", pedido.codigo, erro)
        return redirect(f"/pedido/{pedido.chave}?erro=pagamento")


@require_GET
@limite("pagina_pedido", 60, 600)
def retorno(request, chave):
    """Página do pedido. O gateway devolve a cliente para cá depois de pagar."""
    pedido = get_object_or_404(Pedido.objects.prefetch_related("itens", "pagamentos"), chave=chave)
    gw = gateway_ativo()
    # Confere na hora, sem esperar o webhook (que pode atrasar ou não chegar em teste).
    id_pagamento = request.GET.get("payment_id") or request.GET.get("collection_id")
    try:
        if gw and gw.nome == "mercadopago" and id_pagamento and id_pagamento.isdigit():
            servicos.atualizar("mercadopago", id_pagamento)
    except ErroGateway:
        pass
    servicos.conferir_pendentes(pedido)
    pedido.refresh_from_db()
    return render(
        request,
        "pagamentos/pedido.html",
        {
            "pedido": pedido,
            "pode_pagar": gw is not None and pedido.status == Pedido.Status.AGUARDANDO,
            "whatsapp_url": link_whatsapp_loja(pedido),
            "erro_pagamento": request.GET.get("erro") == "pagamento",
            "medicao": {
                "metaPixel": "".join(ch for ch in ConfiguracaoLoja.atual().meta_pixel_id if ch.isdigit()),
                "ga4": ConfiguracaoLoja.atual().ga4_id.strip(),
                "privacidade": bool(ConfiguracaoLoja.atual().politica_privacidade.strip()),
            },
            "compra": {
                "codigo": pedido.codigo,
                "valor": float(pedido.total),
                "ids": [i.variacao.produto.slug for i in pedido.itens.all() if i.variacao_id],
                "pago": pedido.status in (Pedido.Status.PAGO, Pedido.Status.ENVIADO, Pedido.Status.ENTREGUE),
            },
        },
    )


@csrf_exempt
@require_POST
def webhook(request, nome):
    """POST /api/pagamentos/webhook/<gateway>. Sempre responde rápido; o status vem da API."""
    if nome not in GATEWAYS:
        return HttpResponseNotFound()
    try:
        id_externo = gateway(nome).ler_webhook(request)
    except PermissionError as erro:
        log.warning("Webhook %s recusado: %s", nome, erro)
        return HttpResponse(status=401)
    if id_externo:
        try:
            servicos.atualizar(nome, id_externo)
        except ErroGateway:
            # 500 faz o gateway tentar de novo mais tarde.
            return HttpResponse(status=503)
    return HttpResponse("ok")
