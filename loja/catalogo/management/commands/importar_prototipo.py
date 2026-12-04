"""Carrega no banco os 37 produtos do protótipo (catalogo/dados/prototipo.json).

Uso:
    python manage.py importar_prototipo
    python manage.py importar_prototipo --estoque-demo 3 --visiveis   (para testar)

Pode rodar mais de uma vez: atualiza o que já existe pelo id do protótipo
e não duplica fotos nem variações. Nunca mexe no estoque de verdade, a não
ser com --estoque-demo, que só soma em variações com estoque zero.
"""
import json
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogo.models import Categoria, ImagemProduto, MovimentoEstoque, Produto, Variacao
from catalogo.servicos import movimentar_estoque

DADOS = Path(__file__).resolve().parents[2] / "dados" / "prototipo.json"
IMAGENS_PADRAO = settings.BASE_DIR.parent / "prototipo" / "assets" / "img"

# nome, ordem e pacote padrão de frete (peso g, altura, largura, comprimento em cm).
# Semijoia vai em caixinha pequena; roupa em envelope maior. Ajustar com a loja.
CATEGORIAS = {
    "roupas": ("Roupas", 1, (400, 6, 22, 28)),
    "aneis": ("Anéis", 2, (100, 4, 12, 16)),
    "brincos": ("Brincos", 3, (100, 4, 12, 16)),
}


class Command(BaseCommand):
    help = "Importa o catálogo do protótipo para o banco."

    def add_arguments(self, parser):
        parser.add_argument("--imagens", default=str(IMAGENS_PADRAO), help="Pasta com os .webp do protótipo.")
        parser.add_argument(
            "--estoque-demo",
            type=int,
            default=0,
            help="Coloca N unidades em cada variação com estoque zero (só para teste).",
        )
        parser.add_argument(
            "--visiveis",
            action="store_true",
            help="Deixa todos visíveis; os sem preço aparecem como 'sob consulta' (só para teste).",
        )

    @transaction.atomic
    def handle(self, *args, **opcoes):
        if not DADOS.exists():
            raise CommandError(f"Arquivo não encontrado: {DADOS}")
        pasta_imagens = Path(opcoes["imagens"])
        if not pasta_imagens.is_dir():
            raise CommandError(f"Pasta de imagens não encontrada: {pasta_imagens}")

        dados = json.loads(DADOS.read_text(encoding="utf-8"))
        aros = dados["aros_exemplo"]

        categorias = {}
        for slug, (nome, ordem, (peso, altura, largura, comprimento)) in CATEGORIAS.items():
            categorias[slug], _ = Categoria.objects.get_or_create(
                slug=slug,
                defaults={
                    "nome": nome,
                    "ordem": ordem,
                    "peso_g": peso,
                    "altura_cm": altura,
                    "largura_cm": largura,
                    "comprimento_cm": comprimento,
                },
            )

        criados = atualizados = fotos = 0
        produtos = {}
        for item in dados["produtos"]:
            preco = Decimal(item["preco"]) if item["preco"] else None
            produto, novo = Produto.objects.update_or_create(
                codigo_prototipo=item["id"],
                defaults={
                    "categoria": categorias[item["categoria"]],
                    "nome": item["nome"],
                    "slug": item["id"],
                    "preco": preco,
                    "acabamento": item["acabamento"],
                    "nome_provisorio": item["nome_provisorio"],
                    "foto_baixa_qualidade": item["foto_baixa"],
                },
            )
            if opcoes["visiveis"]:
                produto.visivel = True
                produto.save(update_fields=["visivel"])
            criados += novo
            atualizados += not novo
            produtos[item["id"]] = produto

            self._variacoes(produto, item, aros)
            if not produto.imagens.exists():
                fotos += self._fotos(produto, item, pasta_imagens)

        for item in dados["produtos"]:
            if item["combina"] and item["combina"] in produtos:
                produtos[item["id"]].combina_com.add(produtos[item["combina"]])

        if opcoes["estoque_demo"] > 0:
            for variacao in Variacao.objects.filter(produto__in=produtos.values(), estoque=0):
                movimentar_estoque(
                    variacao.pk,
                    opcoes["estoque_demo"],
                    MovimentoEstoque.Motivo.AJUSTE,
                    observacao="estoque de demonstração (importar_prototipo)",
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"{criados} produto(s) criados, {atualizados} atualizados, {fotos} foto(s) copiadas."
            )
        )

    def _variacoes(self, produto, item, aros):
        if item["categoria"] == "aneis":
            nomes = [f"Aro {aro}" for aro in aros]
        else:
            nomes = ["Único"]
        for ordem, nome in enumerate(nomes):
            sufixo = nome.lower().replace(" ", "").replace("único", "un")
            Variacao.objects.get_or_create(
                produto=produto,
                nome=nome,
                defaults={"sku": f"{item['id']}-{sufixo}".upper(), "ordem": ordem},
            )

    def _fotos(self, produto, item, pasta):
        copiadas = 0
        for ordem, nome in enumerate(item["imagens"]):
            caminho = pasta / f"{nome}.webp"
            if not caminho.exists():
                self.stderr.write(f"Foto não encontrada: {caminho.name}")
                continue
            with caminho.open("rb") as arquivo:
                imagem = ImagemProduto(produto=produto, ordem=ordem, texto_alternativo=produto.nome)
                imagem.arquivo.save(caminho.name, File(arquivo), save=True)
            copiadas += 1
        return copiadas
