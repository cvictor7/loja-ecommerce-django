import json
import urllib.error
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from catalogo.models import Categoria, Produto, Variacao

from . import servicos
from .models import EntregaLocal

RESPOSTA_ME = [
    {"id": 1, "name": "PAC", "price": "32.50", "custom_price": "32.50", "delivery_time": 9,
     "custom_delivery_time": 9, "company": {"id": 1, "name": "Correios"}},
    {"id": 2, "name": "SEDEX", "price": "58.10", "custom_price": "58.10", "delivery_time": 4,
     "custom_delivery_time": 4, "company": {"id": 1, "name": "Correios"}},
    {"id": 3, "name": ".Package", "error": "Transportadora não atende este trecho.",
     "company": {"id": 2, "name": "Jadlog"}},
]

ME_LIGADO = {"MELHOR_ENVIO_TOKEN": "token-teste", "CEP_ORIGEM": "69050000", "MELHOR_ENVIO_SERVICOS": ""}
ME_DESLIGADO = {"MELHOR_ENVIO_TOKEN": "", "CEP_ORIGEM": ""}


class RespostaFalsa:
    def __init__(self, dados):
        self.dados = json.dumps(dados).encode()

    def read(self):
        return self.dados

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FreteBase(TestCase):
    def setUp(self):
        cache.clear()
        EntregaLocal.objects.all().delete()
        cat = Categoria.objects.create(nome="Anéis", slug="aneis")
        self.anel = Produto.objects.create(
            categoria=cat, nome="Anel", slug="anel", preco=Decimal("150.00"), visivel=True
        )
        Variacao.objects.create(produto=self.anel, nome="Aro 16", sku="ANEL-16")
        oculto = Produto.objects.create(categoria=cat, nome="Oculto", slug="oculto", preco=Decimal("10"))
        Variacao.objects.create(produto=oculto, nome="Único", sku="OCULTO-UN")
        self.motoboy = EntregaLocal.objects.create(
            nome="Motoboy", preco=Decimal("12.00"), gratis_acima_de=Decimal("250.00"), prazo_dias=1, ativa=True
        )


class LeituraTest(FreteBase):
    def test_cep(self):
        self.assertEqual(servicos.normalizar_cep("69.050-000"), "69050000")
        with self.assertRaises(ValidationError):
            servicos.normalizar_cep("6905")

    def test_itens(self):
        self.assertEqual(servicos.ler_itens("anel-16:2, ANEL-16"), [("ANEL-16", 3)])
        for ruim in ["", "ANEL-16:0", "ANEL-16:x", "ANEL-16:99"]:
            with self.subTest(ruim=ruim), self.assertRaises(ValidationError):
                servicos.ler_itens(ruim)

    def test_produto_oculto_nao_cota(self):
        with self.assertRaises(ValidationError):
            servicos.cotar("69050000", [("OCULTO-UN", 1)])

    def test_pacote_usa_categoria_e_produto(self):
        self.assertEqual(self.anel.pacote["peso_g"], 100)
        self.anel.peso_g = 250
        self.assertEqual(self.anel.pacote["peso_g"], 250)


@override_settings(**ME_DESLIGADO)
class EntregaPropriaTest(FreteBase):
    def test_manaus_recebe_motoboy(self):
        r = servicos.cotar("69050-000", [("ANEL-16", 1)])
        self.assertEqual([o["nome"] for o in r["opcoes"]], ["Motoboy"])
        self.assertEqual(r["opcoes"][0]["preco"], Decimal("12.00"))

    def test_gratis_acima_do_valor(self):
        r = servicos.cotar("69050000", [("ANEL-16", 2)])  # 300,00
        self.assertEqual(r["opcoes"][0]["preco"], Decimal("0"))

    def test_fora_de_manaus_avisa(self):
        r = servicos.cotar("01310100", [("ANEL-16", 1)])
        self.assertEqual(r["opcoes"], [])
        self.assertIn("WhatsApp", r["avisos"][0])

    def test_desligada_nao_aparece(self):
        self.motoboy.ativa = False
        self.motoboy.save()
        self.assertEqual(servicos.cotar("69050000", [("ANEL-16", 1)])["opcoes"], [])

    def test_valor_a_combinar(self):
        self.motoboy.preco = None
        self.motoboy.save()
        self.assertIsNone(servicos.cotar("69050000", [("ANEL-16", 1)])["opcoes"][0]["preco"])


@override_settings(**ME_LIGADO)
class MelhorEnvioTest(FreteBase):
    @mock.patch("frete.melhor_envio.urllib.request.urlopen")
    def test_junta_correios_e_motoboy(self, urlopen):
        urlopen.return_value = RespostaFalsa(RESPOSTA_ME)
        r = servicos.cotar("69050000", [("ANEL-16", 1)])
        self.assertEqual([o["nome"] for o in r["opcoes"]], ["Motoboy", "Correios SEDEX", "Correios PAC"])
        self.assertEqual(r["opcoes"][2]["prazo"], "9 dias úteis")

        requisicao = urlopen.call_args.args[0]
        corpo = json.loads(requisicao.data)
        self.assertEqual(corpo["from"]["postal_code"], "69050000")
        self.assertEqual(corpo["products"][0]["weight"], 0.1)
        self.assertEqual(corpo["products"][0]["insurance_value"], 150.0)
        self.assertEqual(requisicao.get_header("Authorization"), "Bearer token-teste")
        self.assertIn("sandbox", requisicao.full_url)

    @mock.patch("frete.melhor_envio.urllib.request.urlopen")
    def test_usa_cache(self, urlopen):
        urlopen.return_value = RespostaFalsa(RESPOSTA_ME)
        servicos.cotar("69050000", [("ANEL-16", 1)])
        urlopen.return_value = RespostaFalsa(RESPOSTA_ME)
        servicos.cotar("69050000", [("ANEL-16", 1)])
        self.assertEqual(urlopen.call_count, 1)

    @mock.patch("frete.melhor_envio.urllib.request.urlopen", side_effect=urllib.error.URLError("fora"))
    def test_fora_do_ar_mantem_motoboy(self, _):
        r = servicos.cotar("69050000", [("ANEL-16", 1)])
        self.assertEqual([o["nome"] for o in r["opcoes"]], ["Motoboy"])
        self.assertIn("Correios", r["avisos"][0])


@override_settings(**ME_DESLIGADO)
class ApiTest(FreteBase):
    def test_ok(self):
        r = self.client.get(reverse("frete:calcular"), {"cep": "69050-000", "itens": "ANEL-16:1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["opcoes"][0]["preco"], "12.00")

    def test_erro(self):
        r = self.client.get(reverse("frete:calcular"), {"cep": "123", "itens": "ANEL-16:1"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("CEP", r.json()["erro"])


class MigracaoTest(TestCase):
    def test_entregas_iniciais_desligadas(self):
        nomes = set(EntregaLocal.objects.values_list("nome", flat=True))
        self.assertEqual(nomes, {"Motoboy em Manaus", "Retirada combinada"})
        self.assertFalse(EntregaLocal.objects.filter(ativa=True).exists())


class SobConsultaTest(FreteBase):
    def test_peca_sob_consulta_nao_cota_nem_vende(self):
        Produto.objects.filter(slug="anel").update(preco=None)
        with self.assertRaises(ValidationError):
            servicos.cotar("69050000", [("ANEL-16", 1)])
