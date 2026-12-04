import json
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.test import override_settings
from django.utils import timezone

from catalogo.models import AvisoEstoque, MovimentoEstoque, Variacao
from catalogo.servicos import movimentar_estoque

from . import posvenda, servicos
from .models import ConfiguracaoLoja, Cupom, Pedido
from .tests import PedidoBase, pedido_base


@override_settings(SITE_URL="https://loja.exemplo")
class PosVendaTest(PedidoBase):
    def criar(self, email="ana@exemplo.com"):
        dados = pedido_base(entrega=self.cod_motoboy, itens=[{"sku": "ANEL-16", "quantidade": 1}])
        dados["cliente"]["email"] = email
        p = servicos.criar_pedido(dados)
        mail.outbox.clear()
        return p

    def test_lembrete_de_pagamento_uma_vez(self):
        p = self.criar()
        agora = timezone.now()
        Pedido.objects.filter(pk=p.pk).update(criado_em=agora - timedelta(hours=22), reserva_ate=agora + timedelta(hours=2))
        self.assertEqual(posvenda.rodar()["pagamento"], 1)
        self.assertEqual(posvenda.rodar()["pagamento"], 0)
        self.assertIn("separadas", mail.outbox[0].subject)
        self.assertIn(f"https://loja.exemplo/pedido/{p.chave}", mail.outbox[0].body)

    def test_sem_lembrete_cedo_demais_ou_sem_email(self):
        self.criar()  # reserva vence em 24 h
        p2 = self.criar(email="")
        Pedido.objects.filter(pk=p2.pk).update(criado_em=timezone.now() - timedelta(hours=22),
                                               reserva_ate=timezone.now() + timedelta(hours=1))
        self.assertEqual(posvenda.rodar()["pagamento"], 0)

    def test_pos_venda_com_cupom(self):
        Cupom.objects.create(codigo="VOLTA10", tipo="percentual", valor=10)
        c = ConfiguracaoLoja.atual()
        c.cupom_pos_venda, c.pos_venda_dias = "volta10", 7
        c.save()
        p = self.criar()
        for st in [Pedido.Status.PAGO, Pedido.Status.ENVIADO, Pedido.Status.ENTREGUE]:
            servicos.mudar_status(p.pk, st)
        self.assertEqual(posvenda.rodar()["pos_venda"], 0)  # entregue agora: ainda não
        Pedido.objects.filter(pk=p.pk).update(entregue_em=timezone.now() - timedelta(days=8))
        mail.outbox.clear()
        self.assertEqual(posvenda.rodar()["pos_venda"], 1)
        self.assertIn("VOLTA10", mail.outbox[0].body)
        self.assertIn("@lojademo", mail.outbox[0].body)
        self.assertEqual(posvenda.rodar()["pos_venda"], 0)

    def test_avise_me(self):
        r = self.client.post("/api/avise-me/", json.dumps({"produto": "anel", "email": "Bia@Exemplo.com"}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.client.post("/api/avise-me/", json.dumps({"produto": "anel", "email": "bia@exemplo.com"}),
                         content_type="application/json")  # repetido não duplica
        self.assertEqual(AvisoEstoque.objects.count(), 1)
        self.assertEqual(self.client.post("/api/avise-me/", json.dumps({"produto": "anel", "email": "x"}),
                                          content_type="application/json").status_code, 400)
        # tem estoque (3): já avisa; zera e não avisa de novo até voltar
        AvisoEstoque.objects.all().delete()
        Variacao.objects.filter(sku="ANEL-16").update(estoque=0)
        AvisoEstoque.objects.create(produto=self.var.produto, email="bia@exemplo.com")
        self.assertEqual(posvenda.rodar()["avise_me"], 0)
        movimentar_estoque(self.var.pk, 2, MovimentoEstoque.Motivo.ENTRADA)
        self.assertEqual(posvenda.rodar()["avise_me"], 1)
        self.assertIn("Chegou de novo", mail.outbox[-1].subject)
        self.assertIn("https://loja.exemplo/p/anel", mail.outbox[-1].body)
        self.assertEqual(posvenda.rodar()["avise_me"], 0)
