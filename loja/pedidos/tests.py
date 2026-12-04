import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from urllib.parse import unquote

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Categoria, MovimentoEstoque, Produto, Variacao
from catalogo.servicos import movimentar_estoque
from frete.models import EntregaLocal

from . import servicos
from .models import ConfiguracaoLoja, Pedido


def pedido_base(**extra):
    dados = {
        "cliente": {"nome": "Ana Souza", "whatsapp": "(92) 99111-2233"},
        "endereco": {"cep": "69050-000", "rua": "Rua das Flores", "numero": "10",
                     "bairro": "Centro", "cidade": "Manaus", "uf": "am"},
        "entrega": "",
        "itens": [{"sku": "ANEL-16", "quantidade": 2}],
    }
    dados.update(extra)
    return dados


@override_settings(MELHOR_ENVIO_TOKEN="", CEP_ORIGEM="")
class PedidoBase(TestCase):
    def setUp(self):
        EntregaLocal.objects.all().delete()
        cat = Categoria.objects.create(nome="Anéis", slug="aneis")
        anel = Produto.objects.create(categoria=cat, nome="Anel nó", slug="anel", preco=Decimal("150.00"), visivel=True)
        self.var = Variacao.objects.create(produto=anel, nome="Aro 16", sku="ANEL-16")
        movimentar_estoque(self.var.pk, 3, MovimentoEstoque.Motivo.ENTRADA)
        self.motoboy = EntregaLocal.objects.create(nome="Motoboy", preco=Decimal("15.00"), ativa=True, prazo_dias=1)
        self.retirada = EntregaLocal.objects.create(
            nome="Retirada", preco=Decimal("0"), ativa=True, pede_endereco=False, prazo_dias=2
        )
        self.cod_motoboy = f"local-{self.motoboy.pk}"
        self.cod_retirada = f"local-{self.retirada.pk}"

    def estoque(self):
        self.var.refresh_from_db()
        return self.var.estoque


class CriarPedidoTest(PedidoBase):
    def test_cria_reserva_e_calcula_no_servidor(self):
        pedido = servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy))
        self.assertEqual(pedido.subtotal, Decimal("300.00"))
        self.assertEqual(pedido.frete, Decimal("15.00"))
        self.assertEqual(pedido.total, Decimal("315.00"))
        self.assertEqual(pedido.whatsapp, "5592991112233")
        self.assertEqual(pedido.uf, "AM")
        self.assertEqual(self.estoque(), 1)
        self.assertIsNotNone(pedido.reserva_ate)
        self.assertEqual(pedido.itens.get().produto_nome, "Anel nó")

    def test_preco_do_pedido_nao_muda_depois(self):
        pedido = servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy))
        Produto.objects.update(preco=Decimal("999.00"))
        pedido.refresh_from_db()
        self.assertEqual(pedido.itens.get().preco_unitario, Decimal("150.00"))

    def test_sem_estoque_nao_cria_nada(self):
        with self.assertRaises(ValidationError) as ctx:
            servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy, itens=[{"sku": "ANEL-16", "quantidade": 5}]))
        self.assertIn("só 3", str(ctx.exception))
        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(self.estoque(), 3)

    def test_retirada_dispensa_endereco(self):
        pedido = servicos.criar_pedido(pedido_base(entrega=self.cod_retirada, endereco={"cep": "69050000"}))
        self.assertEqual(pedido.rua, "")
        self.assertEqual(pedido.total, Decimal("300.00"))

    def test_entrega_exige_endereco(self):
        with self.assertRaises(ValidationError):
            servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy, endereco={"cep": "69050000"}))

    def test_entrega_invalida_ou_inventada(self):
        for codigo in ["", "local-999", "me-1"]:
            with self.subTest(codigo=codigo), self.assertRaises(ValidationError):
                servicos.criar_pedido(pedido_base(entrega=codigo))

    def test_whatsapp_invalido(self):
        with self.assertRaises(ValidationError):
            servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy, cliente={"nome": "Ana", "whatsapp": "123"}))

    def test_embalagem_presente(self):
        config = ConfiguracaoLoja.atual()
        config.embalagem_presente_preco = Decimal("12.00")
        config.save()
        pedido = servicos.criar_pedido(
            pedido_base(entrega=self.cod_motoboy, presente={"embalagem": True, "mensagem": "Parabéns!"})
        )
        self.assertEqual(pedido.total, Decimal("327.00"))
        self.assertEqual(pedido.mensagem_presente, "Parabéns!")

    def test_presente_a_combinar(self):
        pedido = servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy, presente={"embalagem": True}))
        self.assertTrue(pedido.presente_a_combinar)
        self.assertEqual(pedido.total, Decimal("315.00"))

    def test_frete_a_combinar(self):
        self.motoboy.preco = None
        self.motoboy.save()
        pedido = servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy))
        self.assertTrue(pedido.entrega_a_combinar)
        self.assertIn("a combinar", servicos.mensagem_whatsapp(pedido))


class StatusTest(PedidoBase):
    def setUp(self):
        super().setUp()
        self.pedido = servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy))

    def test_fluxo_normal(self):
        for status in [Pedido.Status.PAGO, Pedido.Status.ENVIADO, Pedido.Status.ENTREGUE]:
            servicos.mudar_status(self.pedido.pk, status)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status, Pedido.Status.ENTREGUE)
        self.assertIsNone(self.pedido.reserva_ate)

    def test_nao_pula_etapa(self):
        with self.assertRaises(ValidationError):
            servicos.mudar_status(self.pedido.pk, Pedido.Status.ENVIADO)

    def test_cancelar_devolve_uma_vez(self):
        servicos.cancelar_pedido(self.pedido.pk)
        servicos.cancelar_pedido(self.pedido.pk)
        self.assertEqual(self.estoque(), 3)

    def test_enviado_nao_cancela(self):
        servicos.mudar_status(self.pedido.pk, Pedido.Status.PAGO)
        servicos.mudar_status(self.pedido.pk, Pedido.Status.ENVIADO)
        with self.assertRaises(ValidationError):
            servicos.cancelar_pedido(self.pedido.pk)

    def test_reserva_vencida(self):
        pago = servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy, itens=[{"sku": "ANEL-16", "quantidade": 1}]))
        servicos.mudar_status(pago.pk, Pedido.Status.PAGO)
        Pedido.objects.update(reserva_ate=timezone.now() - timedelta(minutes=1))
        call_command("liberar_reservas", stdout=StringIO())
        self.pedido.refresh_from_db()
        pago.refresh_from_db()
        self.assertEqual(self.pedido.status, Pedido.Status.CANCELADO)
        self.assertEqual(pago.status, Pedido.Status.PAGO)
        self.assertEqual(self.estoque(), 2)

    def test_mensagem_whatsapp(self):
        url = servicos.link_whatsapp_loja(self.pedido)
        self.assertTrue(url.startswith("https://wa.me/5592900000000?text="))
        texto = unquote(url.split("text=")[1])
        self.assertIn(self.pedido.codigo, texto)
        self.assertIn("2× Anel nó (Aro 16) · R$ 300,00", texto)
        self.assertIn("*Total: R$ 315,00*", texto)


class ApiPedidoTest(PedidoBase):
    def post(self, dados):
        return self.client.post(reverse("pedidos:criar"), json.dumps(dados), content_type="application/json")

    def test_cria_e_acompanha(self):
        r = self.post(pedido_base(entrega=self.cod_motoboy))
        self.assertEqual(r.status_code, 201)
        corpo = r.json()
        self.assertEqual(corpo["total"], "315.00")
        self.assertIn("wa.me", corpo["whatsapp_url"])
        status = self.client.get(reverse("pedidos:acompanhar", args=[corpo["chave"]])).json()
        self.assertEqual(status["status"], "aguardando")

    def test_erros(self):
        self.assertEqual(self.client.post(reverse("pedidos:criar"), "x", content_type="application/json").status_code, 400)
        r = self.post(pedido_base(entrega="nada"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("entrega", r.json()["erros"])

    def test_painel(self):
        corpo = self.post(pedido_base(entrega=self.cod_motoboy)).json()
        get_user_model().objects.create_superuser("dona", "d@e.com", "senha-forte-123")
        self.client.login(username="dona", password="senha-forte-123")
        pedido = Pedido.objects.get(chave=corpo["chave"])
        for url in [reverse("admin:pedidos_pedido_changelist"), reverse("admin:pedidos_pedido_change", args=[pedido.pk]),
                    reverse("admin:pedidos_configuracaoloja_change", args=[1])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        self.assertRedirects(
            self.client.get(reverse("admin:pedidos_configuracaoloja_changelist")),
            reverse("admin:pedidos_configuracaoloja_change", args=[1]),
        )
        self.client.post(reverse("admin:pedidos_pedido_changelist"),
                         {"action": "cancelar", "_selected_action": [pedido.pk]})
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.Status.CANCELADO)
        self.assertEqual(self.estoque(), 3)


class LiberarSePrecisoTest(PedidoBase):
    def test_libera_uma_vez_por_intervalo(self):
        from django.core.cache import cache

        cache.delete("pedidos:liberar_reservas")
        pedido = servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy))
        Pedido.objects.update(reserva_ate=timezone.now() - timedelta(minutes=1))
        self.assertEqual(servicos.liberar_se_preciso(), 1)
        self.assertEqual(servicos.liberar_se_preciso(), 0)
        pedido.refresh_from_db()
        self.assertEqual(pedido.status, Pedido.Status.CANCELADO)
