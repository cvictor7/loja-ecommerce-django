import json
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from catalogo.models import Produto


@override_settings(MEDIA_ROOT="/tmp/lojademo-teste-midia")
class VitrineTest(TestCase):
    def setUp(self):
        call_command("importar_prototipo", "--visiveis", "--estoque-demo", "1", stdout=StringIO(), stderr=StringIO())

    def dados(self, resposta):
        html = resposta.content.decode()
        inicio = html.index('<script id="dados-loja" type="application/json">') + len('<script id="dados-loja" type="application/json">')
        return json.loads(html[inicio:html.index("</script>", inicio)])

    def test_pagina_abre_com_dados_e_cookie_csrf(self):
        r = self.client.get(reverse("vitrine:loja"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("csrftoken", r.cookies)
        self.assertContains(r, 'name="robots" content="noindex')
        dados = self.dados(r)
        self.assertEqual(len(dados["produtos"]), 37)
        roupas = [p for p in dados["produtos"] if p["cat"] == "roupas"]
        self.assertEqual(len(roupas), 4)
        self.assertTrue(all(p["preco"] is None for p in roupas))  # sob consulta
        anel = next(p for p in dados["produtos"] if p["id"] == "anel-no")
        self.assertEqual(anel["preco"], 183.9)
        self.assertEqual([v["nome"] for v in anel["vars"]], ["Aro 12", "Aro 14", "Aro 16", "Aro 18", "Aro 20"])
        self.assertEqual(anel["combina"], "brinco-raios")
        self.assertEqual({c["slug"] for c in dados["categorias"]}, {"roupas", "aneis", "brincos"})
        self.assertEqual([pt["id"] for pt in dados["look"]["pontos"]], ["top-tomara-que-caia"])

    def test_produto_oculto_nao_aparece(self):
        Produto.objects.filter(slug="anel-no").update(visivel=False)
        ids = {p["id"] for p in self.dados(self.client.get(reverse("vitrine:loja")))["produtos"]}
        self.assertNotIn("anel-no", ids)

    def test_parcelas_so_quando_configurado(self):
        from pedidos.models import ConfiguracaoLoja

        self.assertEqual(self.dados(self.client.get("/"))["config"]["parcelas"], 0)
        c = ConfiguracaoLoja.atual()
        c.parcelas_sem_juros = 3
        c.embalagem_presente_preco = Decimal("10")
        c.save()
        cfg = self.dados(self.client.get("/"))["config"]
        self.assertEqual((cfg["parcelas"], cfg["presentePreco"]), (3, 10.0))

    def test_robots_e_favicon(self):
        self.assertIn("Disallow: /", self.client.get("/robots.txt").content.decode())
        with self.settings(LOJA_INDEXAVEL=True):
            self.assertIn("Disallow: /painel/", self.client.get("/robots.txt").content.decode())
            self.assertNotContains(self.client.get("/"), "noindex")
        self.assertEqual(self.client.get("/favicon.ico").status_code, 301)


@override_settings(MEDIA_ROOT="/tmp/lojademo-teste-midia")
class PaginasSeoTest(TestCase):
    def setUp(self):
        call_command("importar_prototipo", "--visiveis", "--estoque-demo", "1", stdout=StringIO(), stderr=StringIO())

    def test_pagina_de_produto(self):
        r = self.client.get("/p/anel-no")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn("<title>Anel nó cravejado · R$ 183,90 · Loja Demo</title>", html)
        self.assertIn('<meta property="og:type" content="product">', html)
        self.assertIn('content="183.90"', html)
        self.assertIn("http://testserver/media/produtos/anel-no/", html)  # og:image absoluta
        self.assertIn('<link rel="canonical" href="http://testserver/p/anel-no">', html)
        self.assertIn('"@type": "Product"', html)
        self.assertIn('"availability": "https://schema.org/InStock"', html)
        self.assertIn("<h1>Anel nó cravejado</h1>", html)  # conteúdo legível sem JavaScript
        self.assertEqual(self.client.get("/p/anel-no/").status_code, 200)

    def test_esgotado_no_json_ld(self):
        from catalogo.models import Variacao

        Variacao.objects.filter(produto__slug="anel-no").update(estoque=0)
        self.assertContains(self.client.get("/p/anel-no"), "schema.org/OutOfStock")

    def test_categoria_sacola_e_404(self):
        r = self.client.get("/c/brincos")
        self.assertContains(r, "<title>Brincos · Loja Demo</title>")
        self.assertContains(r, 'href="/p/brinco-virginia"')
        self.assertEqual(self.client.get("/sacola").status_code, 200)
        self.assertEqual(self.client.get("/p/nao-existe").status_code, 404)
        self.assertEqual(self.client.get("/c/sapatos").status_code, 404)
        roupa = self.client.get("/p/blusa-preta")
        self.assertContains(roupa, "sob consulta")
        self.assertNotContains(roupa, '"offers"')
        self.assertNotContains(roupa, "product:price:amount")

    def test_json_ld_nao_quebra_script(self):
        from catalogo.models import Produto

        Produto.objects.filter(slug="anel-no").update(descricao="</script><b>x</b>")
        html = self.client.get("/p/anel-no").content.decode()
        self.assertNotIn("</script><b>", html)

    def test_sitemap(self):
        r = self.client.get("/sitemap.xml")
        self.assertEqual(r["Content-Type"], "application/xml")
        corpo = r.content.decode()
        self.assertIn("<loc>http://testserver/p/anel-no</loc>", corpo)
        self.assertIn("blusa-preta", corpo)
        from catalogo.models import Produto

        Produto.objects.filter(slug="blusa-preta").update(visivel=False)
        self.assertNotIn("blusa-preta", self.client.get("/sitemap.xml").content.decode())
        with self.settings(LOJA_INDEXAVEL=True):
            self.assertIn("Sitemap: http://testserver/sitemap.xml", self.client.get("/robots.txt").content.decode())
            self.assertContains(self.client.get("/sacola"), "noindex")


class PoliticasTest(TestCase):
    def test_paginas_so_existem_quando_preenchidas(self):
        from pedidos.models import ConfiguracaoLoja

        self.assertEqual(self.client.get("/trocas").status_code, 404)
        self.assertEqual(self.client.get("/privacidade").status_code, 404)
        c = ConfiguracaoLoja.atual()
        c.politica_trocas = "Você pode desistir em 7 dias.\n\nDefeito: 90 dias."
        c.politica_privacidade = "Usamos seus dados só para o pedido. <script>x</script>"
        c.identificacao = "Maria Exemplo · CPF 000 · Manaus/AM"
        c.save()
        r = self.client.get("/trocas")
        self.assertContains(r, "<p>Você pode desistir em 7 dias.</p>")
        self.assertContains(r, "Maria Exemplo")
        self.assertNotContains(self.client.get("/privacidade"), "<script>x</script>")
        loja = self.client.get("/")
        self.assertContains(loja, 'href="/trocas"')
        self.assertContains(loja, 'href="/privacidade"')


@override_settings(MEDIA_ROOT="/tmp/lojademo-teste-midia-meta")
class CatalogoMetaTest(TestCase):
    def setUp(self):
        call_command("importar_prototipo", "--visiveis", "--estoque-demo", "1", stdout=StringIO(), stderr=StringIO())

    def test_fotos_ganham_jpg_de_600px(self):
        from PIL import Image

        from catalogo.models import ImagemProduto

        img = ImagemProduto.objects.get(produto__slug="brinco-raios")  # original 486 px
        self.assertTrue(img.arquivo_jpg.name.endswith(".jpg"))
        with img.arquivo_jpg.open("rb") as f:
            self.assertGreaterEqual(min(Image.open(f).size), 600)

    def test_feed(self):
        import csv
        import io

        r = self.client.get("/catalogo/meta.csv")
        self.assertEqual(r.status_code, 200)
        linhas = list(csv.DictReader(io.StringIO(r.content.decode())))
        self.assertEqual(len(linhas), 33)
        anel = next(l for l in linhas if l["id"] == "anel-no")
        self.assertEqual(anel["price"], "183.90 BRL")
        self.assertEqual(anel["availability"], "in stock")
        self.assertEqual(anel["link"], "http://testserver/p/anel-no")
        self.assertTrue(anel["image_link"].endswith(".jpg"))
        self.assertEqual((anel["brand"], anel["condition"]), ("Loja Demo", "new"))
        self.assertTrue(anel["description"])

    def test_og_image_em_jpg(self):
        self.assertRegex(self.client.get("/p/anel-no").content.decode(), r'og:image" content="http://testserver/media/[^"]+\.jpg"')


class MedicaoTest(TestCase):
    def test_ids_de_medicao_e_origem_no_pedido(self):
        from decimal import Decimal

        from catalogo.models import Categoria, MovimentoEstoque, Produto, Variacao
        from catalogo.servicos import movimentar_estoque
        from frete.models import EntregaLocal
        from pedidos.models import ConfiguracaoLoja, Pedido

        c = ConfiguracaoLoja.atual()
        c.meta_pixel_id, c.ga4_id = " 1234 5678 ", "G-ABC123"
        c.save()
        r = self.client.get("/")
        self.assertContains(r, '"metaPixel": "12345678"')
        self.assertContains(r, '"ga4": "G-ABC123"')
        self.assertContains(r, "vitrine/medicao.js")

        cat = Categoria.objects.create(nome="Anéis", slug="aneis")
        prod = Produto.objects.create(categoria=cat, nome="Anel", slug="anel", preco=Decimal("50"), visivel=True)
        var = Variacao.objects.create(produto=prod, nome="Único", sku="ANEL-UN")
        movimentar_estoque(var.pk, 2, MovimentoEstoque.Motivo.ENTRADA)
        EntregaLocal.objects.all().delete()
        ret = EntregaLocal.objects.create(nome="Retirada", preco=0, ativa=True, pede_endereco=False)
        with self.settings(MELHOR_ENVIO_TOKEN="", CEP_ORIGEM="", PAGAMENTO_GATEWAY=""):
            resp = self.client.post("/api/pedidos/", json.dumps({
                "cliente": {"nome": "Ana", "whatsapp": "92991112233"}, "endereco": {"cep": "69050000"},
                "entrega": f"local-{ret.pk}", "itens": [{"sku": "ANEL-UN", "quantidade": 1}],
                "origem": {"source": "Instagram", "medium": "story", "campaign": "natal"},
            }), content_type="application/json")
        pedido = Pedido.objects.get(chave=resp.json()["chave"])
        self.assertEqual((pedido.origem, pedido.midia, pedido.campanha), ("instagram", "story", "natal"))
        pagina = self.client.get(f"/pedido/{pedido.chave}")
        self.assertContains(pagina, '"ids": ["anel"]')
        self.assertContains(pagina, '"pago": false')
