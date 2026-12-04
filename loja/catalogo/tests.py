from decimal import Decimal
from io import StringIO
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Categoria, MovimentoEstoque, Produto, Variacao
from .servicos import EstoqueInsuficiente, movimentar_estoque

MIDIA_TESTE = tempfile.mkdtemp()


def criar_produto(**extra):
    categoria, _ = Categoria.objects.get_or_create(slug="aneis", defaults={"nome": "Anéis"})
    dados = {"categoria": categoria, "nome": "Anel teste", "slug": "anel-teste", "preco": Decimal("100.00")}
    dados.update(extra)
    return Produto.objects.create(**dados)


class ProdutoTest(TestCase):
    def test_visivel_sem_preco_e_sob_consulta(self):
        produto = criar_produto(preco=None, visivel=True)
        produto.full_clean()  # permitido: aparece como "sob consulta"

    def test_preco_antigo_precisa_ser_maior(self):
        produto = criar_produto(preco_de=Decimal("90.00"))
        with self.assertRaises(ValidationError):
            produto.full_clean()

    def test_variacao_usa_preco_do_produto(self):
        produto = criar_produto()
        variacao = Variacao.objects.create(produto=produto, nome="Aro 14", sku="T-14")
        self.assertEqual(variacao.preco_final, Decimal("100.00"))
        variacao.preco = Decimal("120.00")
        self.assertEqual(variacao.preco_final, Decimal("120.00"))


class EstoqueTest(TestCase):
    def setUp(self):
        self.variacao = Variacao.objects.create(produto=criar_produto(), nome="Aro 16", sku="T-16")

    def test_entrada_e_venda(self):
        movimentar_estoque(self.variacao.pk, 5, MovimentoEstoque.Motivo.ENTRADA)
        mov = movimentar_estoque(self.variacao.pk, -2, MovimentoEstoque.Motivo.VENDA)
        self.variacao.refresh_from_db()
        self.assertEqual(self.variacao.estoque, 3)
        self.assertEqual(mov.saldo_apos, 3)
        self.assertEqual(self.variacao.produto.estoque_total, 3)

    def test_nao_vende_sem_estoque(self):
        movimentar_estoque(self.variacao.pk, 1, MovimentoEstoque.Motivo.ENTRADA)
        with self.assertRaises(EstoqueInsuficiente):
            movimentar_estoque(self.variacao.pk, -2, MovimentoEstoque.Motivo.VENDA)
        self.variacao.refresh_from_db()
        self.assertEqual(self.variacao.estoque, 1)

    def test_sinal_errado_e_recusado(self):
        with self.assertRaises(ValidationError):
            movimentar_estoque(self.variacao.pk, 2, MovimentoEstoque.Motivo.VENDA)
        with self.assertRaises(ValidationError):
            movimentar_estoque(self.variacao.pk, -2, MovimentoEstoque.Motivo.ENTRADA)
        with self.assertRaises(ValidationError):
            movimentar_estoque(self.variacao.pk, 0, MovimentoEstoque.Motivo.AJUSTE)


@override_settings(MEDIA_ROOT=MIDIA_TESTE)
class ImportacaoEApiTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MIDIA_TESTE, ignore_errors=True)

    def importar(self, *args):
        call_command("importar_prototipo", *args, stdout=StringIO(), stderr=StringIO())

    def test_importa_37_sem_duplicar(self):
        self.importar()
        self.importar()
        self.assertEqual(Produto.objects.count(), 37)
        self.assertEqual(Produto.objects.filter(visivel=True).count(), 0)
        anel = Produto.objects.get(slug="anel-no")
        self.assertEqual(anel.variacoes.count(), 5)
        self.assertEqual(anel.imagens.count(), 1)
        self.assertIn("brinco-raios", anel.combina_com.values_list("slug", flat=True))

    def test_api_so_mostra_visiveis_com_preco(self):
        self.importar("--visiveis", "--estoque-demo", "2")
        resposta = self.client.get(reverse("catalogo:produtos_json"))
        self.assertEqual(resposta.status_code, 200)
        produtos = resposta.json()["produtos"]
        self.assertEqual(len(produtos), 33)  # as 4 roupas não têm preço
        self.assertTrue(all(p["disponivel"] for p in produtos))

        filtrado = self.client.get(reverse("catalogo:produtos_json"), {"categoria": "aneis"}).json()
        self.assertEqual(len(filtrado["produtos"]), 6)

        detalhe = self.client.get(reverse("catalogo:produto_json", args=["anel-no"])).json()
        self.assertEqual(detalhe["preco"], "183.90")
        self.assertEqual(len(detalhe["variacoes"]), 5)

        oculto = self.client.get(reverse("catalogo:produto_json", args=["blusa-preta"]))
        self.assertEqual(oculto.status_code, 404)

    def test_painel_abre(self):
        self.importar("--estoque-demo", "1")
        get_user_model().objects.create_superuser("dona", "dona@exemplo.com", "senha-forte-123")
        self.client.login(username="dona", password="senha-forte-123")
        produto = Produto.objects.get(slug="anel-no")
        variacao = produto.variacoes.first()
        for url in [
            reverse("admin:index"),
            reverse("admin:catalogo_produto_changelist"),
            reverse("admin:catalogo_produto_change", args=[produto.pk]),
            reverse("admin:catalogo_movimentoestoque_add") + f"?variacao={variacao.pk}",
            reverse("admin:catalogo_movimentoestoque_changelist"),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_painel_registra_movimento(self):
        self.importar()
        get_user_model().objects.create_superuser("dona", "dona@exemplo.com", "senha-forte-123")
        self.client.login(username="dona", password="senha-forte-123")
        variacao = Variacao.objects.get(sku="ANEL-NO-ARO16")
        url = reverse("admin:catalogo_movimentoestoque_add")
        self.client.post(url, {"variacao": variacao.pk, "motivo": "entrada", "quantidade": 4, "observacao": ""})
        variacao.refresh_from_db()
        self.assertEqual(variacao.estoque, 4)

        resposta = self.client.post(url, {"variacao": variacao.pk, "motivo": "venda", "quantidade": -9})
        self.assertEqual(resposta.status_code, 200)  # volta o formulário com erro
        variacao.refresh_from_db()
        self.assertEqual(variacao.estoque, 4)

    def test_saude(self):
        self.assertEqual(self.client.get(reverse("catalogo:saude")).json(), {"ok": True})


class BackupTest(TestCase):
    def test_backup_e_restauracao(self):
        import gzip
        import json
        import tempfile

        from django.core.files.storage import storages

        pasta = tempfile.mkdtemp()
        armaz = {
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "backups": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": pasta}},
        }
        criar_produto()
        with override_settings(STORAGES=armaz, BACKUPS_MANTER=2):
            storages._storages = {}
            for _ in range(3):
                call_command("backup_banco", stdout=StringIO())
            destino = storages["backups"]
            arquivos = destino.listdir("")[1]
            self.assertEqual(len(arquivos), 2)
            with destino.open(arquivos[0], "rb") as f:
                dados = json.loads(gzip.decompress(f.read()))
        storages._storages = {}
        self.assertTrue(any(o["model"] == "catalogo.produto" and o["fields"]["slug"] == "anel-teste" for o in dados))
        shutil.rmtree(pasta, ignore_errors=True)
