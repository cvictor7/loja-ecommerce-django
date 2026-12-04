import hashlib
import hmac
import json
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from catalogo.models import Categoria, MovimentoEstoque, Produto, Variacao
from catalogo.servicos import movimentar_estoque
from frete.models import EntregaLocal
from pedidos import servicos as pedidos
from pedidos.models import Pedido

from . import servicos
from .models import Pagamento

CPF_OK = "52998224725"


class Resposta:
    def __init__(self, dados):
        self.dados = json.dumps(dados).encode()

    def read(self):
        return self.dados

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fila(*respostas):
    """Simula o gateway respondendo em sequência e guarda as requisições feitas."""
    chamadas = []

    def urlopen(req, timeout=None):
        chamadas.append(req)
        return Resposta(respostas[len(chamadas) - 1])

    return urlopen, chamadas


class Base(TestCase):
    def setUp(self):
        cache.clear()
        EntregaLocal.objects.all().delete()
        cat = Categoria.objects.create(nome="Anéis", slug="aneis")
        anel = Produto.objects.create(categoria=cat, nome="Anel", slug="anel", preco=Decimal("100.00"), visivel=True)
        self.var = Variacao.objects.create(produto=anel, nome="Aro 16", sku="ANEL-16")
        movimentar_estoque(self.var.pk, 5, MovimentoEstoque.Motivo.ENTRADA)
        self.retirada = EntregaLocal.objects.create(nome="Retirada", preco=0, ativa=True, pede_endereco=False)

    def novo_pedido(self, **cliente):
        return pedidos.criar_pedido({
            "cliente": {"nome": "Ana Souza", "whatsapp": "92991112233", "email": "ana@exemplo.com", **cliente},
            "endereco": {"cep": "69050000"},
            "entrega": f"local-{self.retirada.pk}",
            "itens": [{"sku": "ANEL-16", "quantidade": 1}],
        })


@override_settings(PAGAMENTO_GATEWAY="mercadopago", MP_ACCESS_TOKEN="TEST-123", MP_WEBHOOK_SECRET="segredo", MP_SANDBOX=True,
                   MELHOR_ENVIO_TOKEN="", CEP_ORIGEM="")
class MercadoPagoTest(Base):
    def test_pagar_cria_preferencia_e_redireciona(self):
        pedido = self.novo_pedido()
        urlopen, chamadas = fila({"id": "pref-1", "init_point": "https://mp/prod", "sandbox_init_point": "https://mp/sandbox"})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            r = self.client.get(f"/pedido/{pedido.chave}/pagar")
            r2 = self.client.get(f"/pedido/{pedido.chave}/pagar")  # reaproveita a cobrança
        self.assertRedirects(r, "https://mp/sandbox", fetch_redirect_response=False)
        self.assertRedirects(r2, "https://mp/sandbox", fetch_redirect_response=False)
        self.assertEqual(len(chamadas), 1)
        corpo = json.loads(chamadas[0].data)
        self.assertEqual(corpo["external_reference"], str(pedido.chave))
        self.assertEqual(corpo["items"][0]["unit_price"], 100.0)
        self.assertEqual(chamadas[0].get_header("Authorization"), "Bearer TEST-123")
        self.assertNotIn("notification_url", corpo)  # sem HTTPS em teste local

    def webhook(self, id_pagamento, segredo="segredo"):
        ts, req_id = "1700000000", "req-1"
        manifesto = f"id:{id_pagamento};request-id:{req_id};ts:{ts};"
        assinatura = hmac.new(segredo.encode(), manifesto.encode(), hashlib.sha256).hexdigest()
        return self.client.post(
            f"/api/pagamentos/webhook/mercadopago/?data.id={id_pagamento}&type=payment",
            data="{}", content_type="application/json",
            HTTP_X_SIGNATURE=f"ts={ts},v1={assinatura}", HTTP_X_REQUEST_ID=req_id,
        )

    def test_webhook_aprovado_marca_pago(self):
        pedido = self.novo_pedido()
        Pagamento.objects.create(pedido=pedido, gateway="mercadopago", valor=pedido.total, url_pagamento="https://x")
        urlopen, _ = fila({"id": 987, "status": "approved", "external_reference": str(pedido.chave),
                           "payment_type_id": "bank_transfer", "transaction_amount": 100.0})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            self.assertEqual(self.webhook("987").status_code, 200)
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.Status.PAGO)
        pag = pedido.pagamentos.get()
        self.assertEqual((pag.id_externo, pag.status, pag.metodo), ("987", "aprovado", "pix"))

    def test_webhook_com_assinatura_errada_recusa(self):
        pedido = self.novo_pedido()
        urlopen, chamadas = fila({})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            self.assertEqual(self.webhook("987", segredo="outro").status_code, 401)
        self.assertEqual(chamadas, [])
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.Status.AGUARDANDO)

    def test_valor_menor_nao_marca_pago(self):
        pedido = self.novo_pedido()
        urlopen, _ = fila({"id": 5, "status": "approved", "external_reference": str(pedido.chave), "transaction_amount": 1.0})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            self.webhook("5")
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.Status.AGUARDANDO)
        self.assertIn("menor", pedido.pagamentos.get().problema)

    def test_pago_depois_de_cancelado_fica_sinalizado(self):
        pedido = self.novo_pedido()
        pedidos.cancelar_pedido(pedido.pk)
        urlopen, _ = fila({"id": 6, "status": "approved", "external_reference": str(pedido.chave), "transaction_amount": 100.0})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            self.webhook("6")
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.Status.CANCELADO)
        self.assertIn("cancelado", pedido.pagamentos.get().problema)

    def test_retorno_confere_na_hora(self):
        pedido = self.novo_pedido()
        urlopen, _ = fila({"id": 7, "status": "approved", "external_reference": str(pedido.chave), "transaction_amount": 100.0})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            r = self.client.get(f"/pedido/{pedido.chave}?payment_id=7&status=approved")
        self.assertContains(r, "Pagamento confirmado")

    def test_api_do_pedido_oferece_pagar(self):
        r = self.client.post("/api/pedidos/", json.dumps({
            "cliente": {"nome": "Ana", "whatsapp": "92991112233"}, "endereco": {"cep": "69050000"},
            "entrega": f"local-{self.retirada.pk}", "itens": [{"sku": "ANEL-16", "quantidade": 1}],
        }), content_type="application/json")
        self.assertTrue(r.json()["pagar_url"].endswith("/pagar"))


@override_settings(PAGAMENTO_GATEWAY="asaas", ASAAS_API_KEY="$aact_hmlg_x", ASAAS_SANDBOX=True,
                   ASAAS_WEBHOOK_TOKEN="t" * 40, MELHOR_ENVIO_TOKEN="", CEP_ORIGEM="")
class AsaasTest(Base):
    def test_exige_cpf_valido(self):
        with self.assertRaises(ValidationError):
            self.novo_pedido()
        with self.assertRaises(ValidationError):
            self.novo_pedido(cpf="111.111.111-11")
        self.assertEqual(self.novo_pedido(cpf="529.982.247-25").cpf, CPF_OK)

    def test_cria_cliente_e_fatura(self):
        pedido = self.novo_pedido(cpf=CPF_OK)
        urlopen, chamadas = fila({"id": "cus_1"}, {"id": "pay_1", "invoiceUrl": "https://asaas/i/1", "status": "PENDING"})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            r = self.client.get(f"/pedido/{pedido.chave}/pagar")
        self.assertRedirects(r, "https://asaas/i/1", fetch_redirect_response=False)
        self.assertIn("api-sandbox.asaas.com/v3/customers", chamadas[0].full_url)
        self.assertEqual(chamadas[0].get_header("Access_token"), "$aact_hmlg_x")
        corpo = json.loads(chamadas[1].data)
        self.assertEqual((corpo["customer"], corpo["billingType"], corpo["value"]), ("cus_1", "UNDEFINED", 100.0))
        self.assertEqual(pedido.pagamentos.get().id_externo, "pay_1")

    def test_sem_dominio_cadastrado_cria_sem_retorno(self):
        import urllib.error

        pedido = self.novo_pedido(cpf=CPF_OK)
        chamadas = []
        respostas = [{"id": "cus_1"}, "erro", {"id": "pay_2", "invoiceUrl": "https://asaas/i/2"}]

        def urlopen(req, timeout=None):
            chamadas.append(req)
            r = respostas[len(chamadas) - 1]
            if r == "erro":
                raise urllib.error.HTTPError(req.full_url, 400, "dominio", {}, None)
            return Resposta(r)

        with self.settings(ALLOWED_HOSTS=["loja.exemplo", "testserver"]), \
                mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            r = self.client.get(f"/pedido/{pedido.chave}/pagar", secure=True, HTTP_HOST="loja.exemplo")
        self.assertRedirects(r, "https://asaas/i/2", fetch_redirect_response=False)
        self.assertIn("callback", json.loads(chamadas[1].data))
        self.assertNotIn("callback", json.loads(chamadas[2].data))

    def test_webhook_confirma_pela_api(self):
        pedido = self.novo_pedido(cpf=CPF_OK)
        Pagamento.objects.create(pedido=pedido, gateway="asaas", id_externo="pay_1", valor=pedido.total)
        corpo = json.dumps({"event": "PAYMENT_RECEIVED", "payment": {"id": "pay_1", "status": "RECEIVED"}})
        urlopen, chamadas = fila({"id": "pay_1", "status": "RECEIVED", "externalReference": str(pedido.chave),
                                  "billingType": "PIX", "value": 100.0})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            negado = self.client.post("/api/pagamentos/webhook/asaas/", corpo, content_type="application/json",
                                      HTTP_ASAAS_ACCESS_TOKEN="errado")
            ok = self.client.post("/api/pagamentos/webhook/asaas/", corpo, content_type="application/json",
                                  HTTP_ASAAS_ACCESS_TOKEN="t" * 40)
        self.assertEqual((negado.status_code, ok.status_code), (401, 200))
        self.assertEqual(len(chamadas), 1)  # o status veio da API, não do corpo do webhook
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.Status.PAGO)
        self.assertEqual(pedido.pagamentos.get().metodo, "pix")

    def test_acompanhar_confere_pendente(self):
        pedido = self.novo_pedido(cpf=CPF_OK)
        Pagamento.objects.create(pedido=pedido, gateway="asaas", id_externo="pay_9", valor=pedido.total)
        urlopen, _ = fila({"id": "pay_9", "status": "CONFIRMED", "externalReference": str(pedido.chave), "value": 100.0})
        with mock.patch("pagamentos.gateways.base.urllib.request.urlopen", urlopen):
            r = self.client.get(f"/api/pedidos/{pedido.chave}/")
        self.assertEqual(r.json()["status"], "pago")


@override_settings(PAGAMENTO_GATEWAY="", MELHOR_ENVIO_TOKEN="", CEP_ORIGEM="")
class SemGatewayTest(Base):
    def test_fluxo_whatsapp_continua(self):
        pedido = self.novo_pedido()
        r = self.client.get(f"/pedido/{pedido.chave}")
        self.assertContains(r, "Enviar pedido no WhatsApp")
        self.assertNotContains(r, "Pagar agora")
        self.assertRedirects(self.client.get(f"/pedido/{pedido.chave}/pagar"), f"/pedido/{pedido.chave}?erro=pagamento",
                             fetch_redirect_response=False)
