import json

from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET, require_POST
from config.seguranca import limite

from pagamentos.gateways import gateway_ativo

from . import servicos
from .models import Pedido


def _erro(erro):
    if hasattr(erro, "message_dict"):
        return {"erros": erro.message_dict}
    return {"erros": {"geral": erro.messages}}


@require_POST
@limite("pedido", 10, 3600)
def criar(request):
    """POST /api/pedidos/ (JSON)

    {
      "cliente": {"nome": "Ana", "whatsapp": "92999999999", "email": ""},
      "endereco": {"cep": "69050000", "rua": "...", "numero": "10", "complemento": "",
                   "bairro": "...", "cidade": "Manaus", "uf": "AM"},
      "entrega": "local-1",
      "itens": [{"sku": "ANEL-NO-ARO16", "quantidade": 1}],
      "presente": {"embalagem": true, "mensagem": "Feliz aniversário!"},
      "observacao": ""
    }
    """
    try:
        dados = json.loads(request.body or b"{}")
        if not isinstance(dados, dict):
            raise ValueError
    except ValueError:
        return JsonResponse({"erros": {"geral": ["JSON inválido."]}}, status=400)

    try:
        pedido = servicos.criar_pedido(dados)
    except ValidationError as erro:
        return JsonResponse(_erro(erro), status=400)

    return JsonResponse(
        {
            "codigo": pedido.codigo,
            "chave": str(pedido.chave),
            "total": str(pedido.total),
            "reserva_ate": pedido.reserva_ate.isoformat(),
            "whatsapp_url": servicos.link_whatsapp_loja(pedido),
            "pedido_url": f"/pedido/{pedido.chave}",
            "pagar_url": f"/pedido/{pedido.chave}/pagar" if gateway_ativo() else None,
        },
        status=201,
    )


@require_GET
@limite("acompanhar", 60, 600)
def acompanhar(request, chave):
    """GET /api/pedidos/<chave>/ — a cliente acompanha o pedido pelo link secreto."""
    pedido = Pedido.objects.filter(chave=chave).prefetch_related("itens").first()
    if pedido is None:
        raise Http404("Pedido não encontrado.")
    from pagamentos.servicos import conferir_pendentes

    conferir_pendentes(pedido)
    pedido.refresh_from_db()
    return JsonResponse(
        {
            "codigo": pedido.codigo,
            "status": pedido.status,
            "status_texto": pedido.get_status_display(),
            "total": str(pedido.total),
            "entrega": pedido.entrega_nome,
            "codigo_rastreio": pedido.codigo_rastreio or None,
            "itens": [
                {"nome": i.produto_nome, "variacao": i.variacao_nome, "quantidade": i.quantidade}
                for i in pedido.itens.all()
            ],
        }
    )


@require_GET
@limite("cupom", 30, 600)
def cupom(request):
    """GET /api/cupom/?codigo=BEMVINDA10&itens=SKU:1,SKU:2 — confere o cupom para mostrar na sacola."""
    from decimal import Decimal

    from frete import servicos as frete

    try:
        itens = frete.ler_itens(request.GET.get("itens"))
        _, subtotal = frete._pacotes(itens)
        cupom_obj, desconto = servicos.avaliar_cupom(request.GET.get("codigo"), subtotal)
    except ValidationError as erro:
        msgs = erro.message_dict.get("cupom") if hasattr(erro, "message_dict") else None
        return JsonResponse({"erro": " ".join(msgs or erro.messages)}, status=400)
    if cupom_obj is None:
        return JsonResponse({"erro": "Digite o código do cupom."}, status=400)
    return JsonResponse(
        {
            "codigo": cupom_obj.codigo,
            "tipo": cupom_obj.tipo,
            "valor": str(cupom_obj.valor),
            "desconto": str(desconto if cupom_obj.tipo != "frete" else Decimal("0")),
            "frete_gratis": cupom_obj.tipo == "frete",
        }
    )
