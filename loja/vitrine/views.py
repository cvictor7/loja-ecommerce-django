"""Vitrine: a loja que a cliente vê.

Uma página só (o visual do protótipo). O servidor entrega junto os dados do
banco (peças visíveis, tamanhos, estoque, configuração), e o JavaScript monta
as telas. Frete e pedido vão para a API (/api/frete/ e /api/pedidos/).
"""
import json

from django.conf import settings
from django.http import Http404, HttpResponse
from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.db.models import Prefetch, Q, Sum
from django.shortcuts import redirect, render

from config.seguranca import limite
from django.templatetags.static import static
from django.views.decorators.csrf import ensure_csrf_cookie
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from catalogo.models import Categoria, Produto, Variacao
from pagamentos.gateways import gateway_ativo
from pedidos.models import ConfiguracaoLoja
from pedidos import posvenda
from pedidos.servicos import liberar_se_preciso

# Foto editorial da capa e os pontos "compre o look" (x/y em % da foto).
# O ponto só aparece se a peça estiver visível no site.
LOOK = {
    "img": "vitrine/editorial-pb.webp",
    "alt": "Modelo com top tomara que caia preto e brinco prateado",
    "pontos": [
        {"x": 52, "y": 60, "id": "top-tomara-que-caia"},
    ],
}


def _produtos():
    return (
        Produto.objects.filter(visivel=True, categoria__ativa=True)
        .select_related("categoria")
        .prefetch_related(
            "imagens",
            Prefetch("variacoes", queryset=Variacao.objects.filter(ativa=True).order_by("ordem", "nome")),
            Prefetch("combina_com", queryset=Produto.objects.filter(visivel=True)),
        )
        .annotate(_estoque_total=Sum("variacoes__estoque", filter=Q(variacoes__ativa=True)))
        .order_by("categoria__ordem", "-destaque", "nome")
    )


def dados_vitrine(request):
    config = ConfiguracaoLoja.atual()
    produtos = []
    for p in _produtos():
        imagens = [img.arquivo.url for img in p.imagens.all()]
        jpgs = [img.url_compartilhar for img in p.imagens.all()]
        if not imagens:
            continue
        combina = [c.slug for c in p.combina_com.all()]
        produtos.append(
            {
                "id": p.slug,
                "cat": p.categoria.slug,
                "nome": p.nome,
                "preco": float(p.preco) if p.preco is not None else None,  # None = sob consulta
                "de": float(p.preco_de) if p.preco_de else None,
                "acab": p.acabamento or None,
                "imgs": imagens,
                "jpgs": jpgs,
                "combina": combina[0] if combina else None,
                "destaque": p.destaque,
                "desc": p.descricao,
                "material": p.material,
                "disp": p.estoque_total > 0,
                "vars": [
                    {"nome": v.nome, "sku": v.sku, "disp": v.estoque > 0, "max": max(0, min(v.estoque, 10)),
                     "preco": float(v.preco_final) if v.preco_final is not None else None}
                    for v in p.variacoes.all()
                ],
            }
        )
    slugs = {p["id"] for p in produtos}
    categorias = [
        {"slug": c.slug, "nome": c.nome.lower()}
        for c in Categoria.objects.filter(ativa=True)
        if any(p["cat"] == c.slug for p in produtos)
    ]
    return {
        "config": {
            "whatsapp": config.whatsapp,
            "instagram": config.instagram,
            "bio": config.bio,
            "atendimento": {
                "texto": config.atendimento_texto,
                "dias": [int(d) for d in config.atendimento_dias.split(",") if d.strip().isdigit()],
                "abre": config.atendimento_abre,
                "fecha": config.atendimento_fecha,
            },
            "fuso": settings.TIME_ZONE,
            "parcelas": config.parcelas_sem_juros if config.parcelas_sem_juros > 1 else 0,
            "presente": config.embalagem_presente_ativa,
            "presentePreco": float(config.embalagem_presente_preco)
            if config.embalagem_presente_preco is not None
            else None,
            "reservaHoras": config.reserva_horas,
            "trocas": config.politica_trocas,
            "temPrivacidade": bool(config.politica_privacidade.strip()),
            "metaPixel": "".join(ch for ch in config.meta_pixel_id if ch.isdigit()),
            "ga4": config.ga4_id.strip(),
            "identificacao": config.identificacao,
            "pagamentoOnline": gateway_ativo() is not None,
            "pedeCpf": bool(gateway_ativo() and gateway_ativo().pede_cpf),
        },
        "categorias": categorias,
        "produtos": produtos,
        "look": {
            "img": static(LOOK["img"]),
            "alt": LOOK["alt"],
            "pontos": [pt for pt in LOOK["pontos"] if pt["id"] in slugs],
        },
    }


def _reais(valor):
    if valor is None:
        return "sob consulta"
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _json_ld(dados):
    # "<" escapado para o JSON nunca fechar a tag <script> antes da hora.
    return mark_safe(json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c"))


def _seo(request, dados, tipo, slug):
    """Título, descrição, imagem e conteúdo de cada página, gerados no servidor.

    É o que o Google lê e o que aparece na prévia do link no WhatsApp/Instagram.
    Depois o JavaScript assume a navegação.
    """
    base = request.build_absolute_uri("/").rstrip("/")
    categorias = {c["slug"]: c["nome"] for c in dados["categorias"]}
    seo = {
        "titulo": "Loja Demo · roupas, anéis e brincos · Manaus",
        "descricao": "Loja Demo, loja on-line de Manaus: roupas, anéis e brincos. Entrega em Manaus e envio para todo o Brasil.",
        "imagem": request.build_absolute_uri(static("marca/og-loja.jpg")),
        "canonical": base + "/",
        "og_tipo": "website",
        "produto": None,
        "categoria": None,
        "lista": [],
        "json_ld": None,
    }
    if tipo == "p":
        produto = next((p for p in dados["produtos"] if p["id"] == slug), None)
        if produto is None:
            return None
        resumo = produto["desc"].strip().split("\n")[0][:150] if produto["desc"] else ""
        seo.update(
            {
                "titulo": f"{produto['nome']} · {_reais(produto['preco'])} · Loja Demo"
                if produto["preco"] is not None
                else f"{produto['nome']} · Loja Demo",
                "descricao": resumo
                or (
                    (
                        f"{produto['nome']} por {_reais(produto['preco'])} na Loja Demo, Manaus. "
                        if produto["preco"] is not None
                        else f"{produto['nome']} na Loja Demo, Manaus. Preço sob consulta pelo WhatsApp. "
                    )
                    + f"{'Disponível' if produto['disp'] else 'Esgotado no momento'}. "
                    "Entrega em Manaus e envio para todo o Brasil."
                ),
                "imagem": request.build_absolute_uri(produto["jpgs"][0]),
                "canonical": f"{base}/p/{slug}",
                "og_tipo": "product",
                "produto": {**produto, "preco_fmt": _reais(produto["preco"]), "cat_nome": categorias.get(produto["cat"], "")},
                "json_ld": _json_ld(
                    {
                        "@context": "https://schema.org",
                        "@type": "Product",
                        "name": produto["nome"],
                        "image": [request.build_absolute_uri(u) for u in produto["jpgs"]],
                        "description": produto["desc"] or produto["nome"],
                        "sku": produto["vars"][0]["sku"] if produto["vars"] else produto["id"],
                        "brand": {"@type": "Brand", "name": "Loja Demo"},
                        "category": categorias.get(produto["cat"], ""),
**(
                            {
                                "offers": {
                                    "@type": "Offer",
                                    "url": f"{base}/p/{slug}",
                                    "priceCurrency": "BRL",
                                    "price": f"{produto['preco']:.2f}",
                                    "availability": "https://schema.org/InStock"
                                    if produto["disp"]
                                    else "https://schema.org/OutOfStock",
                                }
                            }
                            if produto["preco"] is not None
                            else {}
                        ),
                    }
                ),
            }
        )
    elif tipo == "c":
        if slug not in categorias:
            return None
        lista = [p for p in dados["produtos"] if p["cat"] == slug]
        seo.update(
            {
                "titulo": f"{categorias[slug].capitalize()} · Loja Demo",
                "descricao": f"{len(lista)} opções de {categorias[slug]} na Loja Demo, Manaus. Entrega em Manaus e envio para todo o Brasil.",
                "imagem": request.build_absolute_uri(lista[0]["jpgs"][0]) if lista else seo["imagem"],
                "canonical": f"{base}/c/{slug}",
                "categoria": categorias[slug],
                "lista": [{**p, "preco_fmt": _reais(p["preco"])} for p in lista],
            }
        )
    elif tipo == "sacola":
        seo.update({"titulo": "Sacola · Loja Demo", "canonical": f"{base}/sacola"})
    else:
        seo["lista"] = [{**p, "preco_fmt": _reais(p["preco"])} for p in dados["produtos"] if p["disp"]][:24]
    return seo


@require_GET
@ensure_csrf_cookie
def loja(request, tipo=None, slug=None):
    liberar_se_preciso()
    posvenda.rodar_se_preciso()
    dados = dados_vitrine(request)
    seo = _seo(request, dados, tipo, slug)
    status = 200
    if seo is None:
        status = 404
        seo = _seo(request, dados, None, None)
        seo["titulo"] = "Página não encontrada · Loja Demo"
    return render(
        request,
        "vitrine/loja.html",
        {
            "dados": dados,
            "seo": seo,
            "categorias": dados["categorias"],
            "indexavel": settings.LOJA_INDEXAVEL and tipo != "sacola" and status == 200,
        },
        status=status,
    )


PAGINAS = {
    "trocas": ("Trocas e devoluções", "politica_trocas"),
    "privacidade": ("Política de privacidade", "politica_privacidade"),
}


@require_GET
def politica(request, pagina):
    titulo, campo = PAGINAS[pagina]
    config = ConfiguracaoLoja.atual()
    texto = getattr(config, campo).strip()
    if not texto:
        raise Http404
    return render(request, "vitrine/politica.html", {"titulo": titulo, "texto": texto, "config": config})


@require_POST
@limite("avise_me", 10, 3600)
def avise_me(request):
    """POST /api/avise-me/ {"produto": "<slug>", "email": "..."} — pede aviso quando a peça voltar."""
    from django.core.exceptions import ValidationError as ErroValidacao
    from django.core.validators import validate_email

    from catalogo.models import AvisoEstoque

    try:
        dados = json.loads(request.body or b"{}")
        email = str(dados.get("email", "")).strip().lower()[:254]
        validate_email(email)
    except (ValueError, ErroValidacao):
        return JsonResponse({"erro": "Confira o e-mail."}, status=400)
    produto = Produto.objects.filter(slug=str(dados.get("produto", "")), visivel=True).first()
    if produto is None:
        return JsonResponse({"erro": "Peça não encontrada."}, status=404)
    if AvisoEstoque.objects.filter(email=email, avisado_em__isnull=True).count() >= 20:
        return JsonResponse({"erro": "Muitos avisos para este e-mail."}, status=429)
    AvisoEstoque.objects.get_or_create(produto=produto, email=email, avisado_em=None)
    return JsonResponse({"ok": True}, status=201)


@require_GET
def catalogo_meta(request):
    """Catálogo para o Instagram/Facebook (Commerce Manager > Fontes de dados > Feed programado).

    Também serve para o Google Merchant Center: os nomes das colunas são os mesmos.
    """
    import csv

    base = request.build_absolute_uri("/").rstrip("/")
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Cache-Control"] = "public, max-age=3600"
    escritor = csv.writer(resposta)
    escritor.writerow([
        "id", "title", "description", "availability", "condition", "price", "sale_price",
        "link", "image_link", "additional_image_link", "brand", "product_type", "item_group_id",
    ])
    for p in dados_vitrine(request)["produtos"]:
        if p["preco"] is None:  # o Meta exige preço: peça sob consulta fica fora do catálogo
            continue
        descricao = " ".join(x for x in [p["desc"].strip(), p["material"].strip()] if x) or (
            f"{p['nome']} · Loja Demo, loja on-line de Manaus. Entrega em Manaus e envio para todo o Brasil."
        )
        preco_cheio, promo = (p["de"], p["preco"]) if p["de"] else (p["preco"], None)
        imagens = [request.build_absolute_uri(u) for u in p["jpgs"]]
        escritor.writerow([
            p["id"],
            p["nome"][:150],
            descricao[:5000],
            "in stock" if p["disp"] else "out of stock",
            "new",
            f"{preco_cheio:.2f} BRL",
            f"{promo:.2f} BRL" if promo else "",
            f"{base}/p/{p['id']}",
            imagens[0],
            ",".join(imagens[1:10]),
            "Loja Demo",
            p["cat"],
            p["id"],
        ])
    return resposta


@require_GET
def sitemap(request):
    base = request.build_absolute_uri("/").rstrip("/")
    urls = [(base + "/", None)]
    for c in Categoria.objects.filter(ativa=True):
        urls.append((f"{base}/c/{c.slug}", None))
    for p in Produto.objects.filter(visivel=True, categoria__ativa=True).only("slug", "atualizado_em"):
        urls.append((f"{base}/p/{p.slug}", p.atualizado_em.date().isoformat()))
    linhas = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, mod in urls:
        linhas.append(f"<url><loc>{escape(loc)}</loc>" + (f"<lastmod>{mod}</lastmod>" if mod else "") + "</url>")
    linhas.append("</urlset>")
    return HttpResponse("\n".join(linhas), content_type="application/xml")


@require_GET
def favicon(request):
    return redirect(static("marca/favicon.ico"), permanent=True)


@require_GET
def robots(request):
    if settings.LOJA_INDEXAVEL:
        texto = (
            "User-agent: *\nDisallow: /painel/\nDisallow: /api/\nDisallow: /sacola\n"
            f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}\n"
        )
    else:
        texto = "User-agent: *\nDisallow: /\n"
    return HttpResponse(texto, content_type="text/plain")
