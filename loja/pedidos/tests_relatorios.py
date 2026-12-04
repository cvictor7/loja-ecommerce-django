import csv
import io
from decimal import Decimal

from django.contrib.auth import get_user_model

from . import servicos
from .models import Cupom, Pedido
from .tests import PedidoBase, pedido_base


class RelatoriosTest(PedidoBase):
    def setUp(self):
        super().setUp()
        Cupom.objects.create(codigo="DEZ", tipo="valor", valor=10)
        a = servicos.criar_pedido({**pedido_base(entrega=self.cod_motoboy, itens=[{"sku": "ANEL-16", "quantidade": 2}]),
                                   "cupom": "DEZ", "origem": {"source": "instagram", "medium": "story"}})
        servicos.mudar_status(a.pk, Pedido.Status.PAGO)
        servicos.criar_pedido(pedido_base(entrega=self.cod_motoboy, itens=[{"sku": "ANEL-16", "quantidade": 1}]))  # não pago
        get_user_model().objects.create_superuser("dona", "d@e.com", "senha-forte-123")

    def test_pagina(self):
        self.assertEqual(self.client.get("/painel/relatorios/").status_code, 302)  # precisa entrar
        self.client.login(username="dona", password="senha-forte-123")
        r = self.client.get("/painel/relatorios/?periodo=90")
        self.assertContains(r, "R$ 305,00")  # 300 + 15 - 10
        self.assertNotContains(r, "height: 100,0%")
        self.assertContains(r, "50%")  # 1 de 2 pedidos pagos
        self.assertContains(r, "instagram")
        self.assertContains(r, "Anel nó")
        self.assertContains(r, "DEZ")

    def test_planilha(self):
        self.client.login(username="dona", password="senha-forte-123")
        r = self.client.get("/painel/relatorios/pedidos.csv?periodo=30")
        self.assertIn("attachment", r["Content-Disposition"])
        linhas = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(linhas[0][0], "pedido")
        self.assertEqual(len(linhas), 3)
        pago = next(l for l in linhas if l[2] == "Pago")
        self.assertEqual((pago[12], pago[13], pago[14], pago[17]), ("DEZ", "10,00", "305,00", "instagram"))
        self.assertIn("2x Anel nó (Aro 16)", pago[8])
