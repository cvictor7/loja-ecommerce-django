import json
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings

from .models import ConfiguracaoLoja, Pedido
from . import servicos
from .tests import PedidoBase, pedido_base


@override_settings(SITE_URL="https://loja.exemplo")
class AvisosTest(PedidoBase):
    def setUp(self):
        super().setUp()
        c = ConfiguracaoLoja.atual()
        c.email_avisos = "dona@lojademo.com"
        c.save()

    def criar(self, **cliente):
        dados = pedido_base(entrega=self.cod_motoboy)
        dados["cliente"].update(cliente)
        with self.captureOnCommitCallbacks(execute=True):
            return servicos.criar_pedido(dados)

    def test_pedido_novo_avisa_dona_e_cliente(self):
        pedido = self.criar(email="ana@exemplo.com")
        self.assertEqual([m.to for m in mail.outbox], [["dona@lojademo.com"], ["ana@exemplo.com"]])
        dona, cliente = mail.outbox
        self.assertIn(pedido.codigo, dona.subject)
        self.assertIn("https://loja.exemplo/painel/pedidos/pedido/", dona.body)
        self.assertEqual(dona.reply_to, ["ana@exemplo.com"])
        self.assertIn(f"https://loja.exemplo/pedido/{pedido.chave}", cliente.body)
        self.assertIn("2x Anel nó (aro 16): R$ 300,00", cliente.body)
        self.assertIn("text/html", cliente.alternatives[0][1])

    def test_sem_email_da_cliente_so_dona(self):
        self.criar()
        self.assertEqual(len(mail.outbox), 1)

    def test_pago_e_enviado(self):
        pedido = self.criar(email="ana@exemplo.com")
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            servicos.mudar_status(pedido.pk, Pedido.Status.PAGO)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Pago", mail.outbox[0].subject)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            servicos.mudar_status(pedido.pk, Pedido.Status.ENVIADO, codigo_rastreio="AA123BR")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("AA123BR", mail.outbox[0].body)

    def test_falha_no_envio_nao_derruba_pedido(self):
        with mock.patch("pedidos.avisos.EmailMultiAlternatives.send", side_effect=OSError("smtp fora")):
            pedido = self.criar(email="ana@exemplo.com")
        self.assertTrue(Pedido.objects.filter(pk=pedido.pk).exists())


@override_settings(RESEND_API_KEY="re_teste", EMAIL_BACKEND="pedidos.email_resend.ResendBackend",
                   DEFAULT_FROM_EMAIL="Loja Demo <pedidos@lojademo.com>")
class ResendTest(TestCase):
    def test_monta_requisicao(self):
        from django.core.mail import EmailMultiAlternatives

        capturado = {}

        class Resp:
            def read(self):
                return b'{"id":"1"}'

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(req, timeout=None):
            capturado["req"] = req
            return Resp()

        msg = EmailMultiAlternatives("Oi", "texto", to=["a@b.com"], reply_to=["c@d.com"])
        msg.attach_alternative("<p>oi</p>", "text/html")
        with mock.patch("pedidos.email_resend.urllib.request.urlopen", urlopen):
            self.assertEqual(msg.send(), 1)
        corpo = json.loads(capturado["req"].data)
        self.assertEqual(corpo["from"], "Loja Demo <pedidos@lojademo.com>")
        self.assertEqual((corpo["to"], corpo["html"], corpo["reply_to"]), (["a@b.com"], "<p>oi</p>", ["c@d.com"]))
        self.assertEqual(capturado["req"].get_header("Authorization"), "Bearer re_teste")
