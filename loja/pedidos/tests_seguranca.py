import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings

from config.seguranca import LOGIN_MAX_ERROS, ip_cliente

from . import servicos
from .models import Pedido
from .tests import PedidoBase, pedido_base


@override_settings(LIMITES_ATIVOS=True)
class LimiteDePedidosTest(PedidoBase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def test_mesmo_whatsapp_nao_segura_estoque_com_pedidos_sem_pagar(self):
        unidade = [{"sku": "ANEL-16", "quantidade": 1}]
        for _ in range(servicos.MAX_PEDIDOS_ABERTOS):
            servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy, itens=unidade))
        resposta = self.client.post(
            "/api/pedidos/",
            json.dumps(pedido_base(entrega=self.cod_motoboy, itens=unidade)),
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("esperando pagamento", " ".join(resposta.json()["erros"]["geral"]))
        self.assertEqual(Pedido.objects.count(), servicos.MAX_PEDIDOS_ABERTOS)

    def test_muitas_tentativas_do_mesmo_ip_recebem_429(self):
        corpo = json.dumps(pedido_base(entrega="nao-existe"))
        codigos = [
            self.client.post("/api/pedidos/", corpo, content_type="application/json").status_code
            for _ in range(11)
        ]
        self.assertEqual(codigos[:10], [400] * 10)
        self.assertEqual(codigos[10], 429)
        self.assertIn("Muitas tentativas", " ".join(
            self.client.post("/api/pedidos/", corpo, content_type="application/json").json()["erros"]["geral"]
        ))

    def test_ip_diferente_nao_e_bloqueado_pelo_outro(self):
        corpo = json.dumps(pedido_base(entrega="nao-existe"))
        for _ in range(11):
            self.client.post("/api/pedidos/", corpo, content_type="application/json", HTTP_TRUE_CLIENT_IP="1.1.1.1")
        outro = self.client.post("/api/pedidos/", corpo, content_type="application/json", HTTP_TRUE_CLIENT_IP="2.2.2.2")
        self.assertEqual(outro.status_code, 400)

    def test_cupom_tem_limite(self):
        codigos = [self.client.get("/api/cupom/?codigo=CHUTE&itens=ANEL-16:1").status_code for _ in range(31)]
        self.assertEqual(codigos[-1], 429)


class IpClienteTest(TestCase):
    def test_usa_cabecalho_da_cloudflare_e_ignora_x_forwarded_for(self):
        rf = RequestFactory()
        req = rf.get("/", HTTP_X_FORWARDED_FOR="6.6.6.6", HTTP_TRUE_CLIENT_IP="200.1.2.3", REMOTE_ADDR="10.0.0.1")
        self.assertEqual(ip_cliente(req), "200.1.2.3")
        req = rf.get("/", HTTP_X_FORWARDED_FOR="6.6.6.6", REMOTE_ADDR="10.0.0.1")
        self.assertEqual(ip_cliente(req), "10.0.0.1")


@override_settings(LIMITES_ATIVOS=True)
class LoginDoPainelTest(TestCase):
    def setUp(self):
        cache.clear()
        get_user_model().objects.create_superuser("dona", "", "senha-boa-123")

    def entrar(self, senha):
        return self.client.post("/painel/login/", {"username": "dona", "password": senha, "next": "/painel/"})

    def test_bloqueia_depois_de_varias_senhas_erradas(self):
        for _ in range(LOGIN_MAX_ERROS):
            self.assertEqual(self.entrar("errada").status_code, 200)
        bloqueado = self.entrar("senha-boa-123")
        self.assertEqual(bloqueado.status_code, 429)
        self.assertContains(bloqueado, "Muitas senhas erradas", status_code=429)

    def test_acerto_zera_os_erros(self):
        for _ in range(LOGIN_MAX_ERROS - 1):
            self.entrar("errada")
        self.assertEqual(self.entrar("senha-boa-123").status_code, 302)
        self.client.logout()
        for _ in range(LOGIN_MAX_ERROS - 1):
            self.entrar("errada")
        self.assertEqual(self.entrar("senha-boa-123").status_code, 302)


class CabecalhosTest(TestCase):
    def test_cabecalhos_de_seguranca(self):
        r = self.client.get("/saude/")
        self.assertIn("frame-ancestors", r["Content-Security-Policy"])
        self.assertIn("camera=()", r["Permissions-Policy"])
        self.assertEqual(r["X-Frame-Options"], "DENY")

    def test_painel_nao_fica_em_cache_nem_no_google(self):
        r = self.client.get("/painel/login/")
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertIn("noindex", r["X-Robots-Tag"])
