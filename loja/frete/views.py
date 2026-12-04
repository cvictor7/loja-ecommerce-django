from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from config.seguranca import limite

from . import servicos


def _texto(valor):
    return None if valor is None else str(valor)


@require_GET
@limite("frete", 60, 600)
def calcular(request):
    """GET /api/frete/?cep=69050000&itens=ANEL-NO-ARO16:1,BRINCO-ONDAS-UN:2"""
    try:
        itens = servicos.ler_itens(request.GET.get("itens"))
        resultado = servicos.cotar(request.GET.get("cep"), itens)
    except ValidationError as erro:
        return JsonResponse({"erro": " ".join(erro.messages)}, status=400)

    return JsonResponse(
        {
            "cep": resultado["cep"],
            "subtotal": _texto(resultado["subtotal"]),
            "opcoes": [{**op, "preco": _texto(op["preco"])} for op in resultado["opcoes"]],
            "avisos": resultado["avisos"],
        }
    )
