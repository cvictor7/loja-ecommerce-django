"""API pública de leitura do catálogo.

Serve para o site da loja (e o protótipo) buscarem produtos direto do
banco, em vez do arquivo produtos.js. Só mostra produtos visíveis.
"""
from django.db.models import Prefetch, Q, Sum
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET

from .models import Produto, Variacao


def _produtos_publicos():
    return (
        Produto.objects.filter(visivel=True, categoria__ativa=True, preco__isnull=False)
        .select_related("categoria")
        .prefetch_related(
            "imagens",
            Prefetch("variacoes", queryset=Variacao.objects.filter(ativa=True)),
            Prefetch("combina_com", queryset=Produto.objects.filter(visivel=True)),
        )
        .annotate(_estoque_total=Sum("variacoes__estoque", filter=Q(variacoes__ativa=True)))
    )


def _serializar(produto, request):
    return {
        "id": produto.slug,
        "categoria": produto.categoria.slug,
        "nome": produto.nome,
        "descricao": produto.descricao,
        "material": produto.material,
        "acabamento": produto.acabamento or None,
        "preco": str(produto.preco),
        "preco_de": str(produto.preco_de) if produto.preco_de else None,
        "disponivel": produto.estoque_total > 0,
        "imagens": [
            {"url": request.build_absolute_uri(img.arquivo.url), "alt": img.texto_alternativo or produto.nome}
            for img in produto.imagens.all()
        ],
        "variacoes": [
            {
                "nome": v.nome,
                "sku": v.sku,
                "preco": str(v.preco_final),
                "disponivel": v.estoque > 0,
            }
            for v in produto.variacoes.all()
        ],
        "combina_com": [p.slug for p in produto.combina_com.all()],
    }


@require_GET
def lista_produtos(request):
    qs = _produtos_publicos()
    categoria = request.GET.get("categoria")
    if categoria:
        qs = qs.filter(categoria__slug=categoria)
    acabamento = request.GET.get("acabamento")
    if acabamento:
        qs = qs.filter(acabamento=acabamento)
    return JsonResponse({"produtos": [_serializar(p, request) for p in qs]})


@require_GET
def detalhe_produto(request, slug):
    produto = _produtos_publicos().filter(slug=slug).first()
    if produto is None:
        raise Http404("Produto não encontrado.")
    return JsonResponse(_serializar(produto, request))


@require_GET
def saude(request):
    """Usado pelo monitor (UptimeRobot) para saber se o sistema está de pé."""
    Produto.objects.exists()
    return JsonResponse({"ok": True})
