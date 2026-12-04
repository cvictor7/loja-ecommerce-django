import json
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.utils import timezone

from . import servicos
from .models import Cupom, Pedido
from .tests import PedidoBase, pedido_base


class CupomTest(PedidoBase):
    def criar(self, codigo, **extra):
        dados = pedido_base(entrega=self.cod_motoboy, cupom=codigo)
        dados.update(extra)
        return servicos.criar_pedido(dados)

    def test_percentual(self):
        Cupom.objects.create(codigo="bem vinda10", tipo="percentual", valor=10)
        pedido = self.criar("bemvinda10")  # subtotal 300 + frete 15
        self.assertEqual((pedido.cupom_codigo, pedido.desconto, pedido.total), ("BEMVINDA10", Decimal("30.00"), Decimal("285.00")))
        self.assertIn("Cupom BEMVINDA10: − R$ 30,00", servicos.mensagem_whatsapp(pedido))

    def test_valor_e_frete_gratis(self):
        Cupom.objects.create(codigo="MENOS50", tipo="valor", valor=50)
        Cupom.objects.create(codigo="FRETE", tipo="frete")
        self.assertEqual(self.criar("MENOS50").total, Decimal("265.00"))
        self.assertEqual(self.criar("FRETE", itens=[{"sku": "ANEL-16", "quantidade": 1}]).total, Decimal("150.00"))

    def test_regras(self):
        agora = timezone.now()
        Cupom.objects.create(codigo="VENCIDO", tipo="valor", valor=10, fim=agora - timedelta(days=1))
        Cupom.objects.create(codigo="FUTURO", tipo="valor", valor=10, inicio=agora + timedelta(days=1))
        Cupom.objects.create(codigo="MINIMO", tipo="valor", valor=10, minimo=500)
        Cupom.objects.create(codigo="DESLIGADO", tipo="valor", valor=10, ativo=False)
        for codigo in ["NAOEXISTE", "VENCIDO", "FUTURO", "MINIMO", "DESLIGADO"]:
            with self.subTest(codigo=codigo), self.assertRaises(ValidationError):
                self.criar(codigo)
        self.assertEqual(Pedido.objects.count(), 0)
        self.var.refresh_from_db()
        self.assertEqual(self.var.estoque, 3)  # cupom recusado não reserva estoque

    def test_limite_e_um_por_cliente(self):
        Cupom.objects.create(codigo="UMA", tipo="valor", valor=5, limite_usos=1)
        Cupom.objects.create(codigo="CLIENTE", tipo="valor", valor=5, um_por_cliente=True)
        p1 = self.criar("UMA", itens=[{"sku": "ANEL-16", "quantidade": 1}])
        with self.assertRaises(ValidationError):
            self.criar("UMA", itens=[{"sku": "ANEL-16", "quantidade": 1}])
        servicos.cancelar_pedido(p1.pk)  # cancelado libera o uso
        self.criar("UMA", itens=[{"sku": "ANEL-16", "quantidade": 1}])
        self.criar("CLIENTE", itens=[{"sku": "ANEL-16", "quantidade": 1}])
        with self.assertRaises(ValidationError):
            self.criar("CLIENTE", itens=[{"sku": "ANEL-16", "quantidade": 1}])

    def test_api(self):
        Cupom.objects.create(codigo="DEZ", tipo="percentual", valor=10, minimo=200)
        ok = self.client.get("/api/cupom/", {"codigo": "dez", "itens": "ANEL-16:2"})
        self.assertEqual(ok.json()["desconto"], "30.00")
        ruim = self.client.get("/api/cupom/", {"codigo": "dez", "itens": "ANEL-16:1"})
        self.assertEqual(ruim.status_code, 400)
        self.assertIn("a partir de R$ 200,00", ruim.json()["erro"])
        r = self.client.post("/api/pedidos/", json.dumps(pedido_base(entrega=self.cod_motoboy, cupom="NADA")),
                             content_type="application/json")
        self.assertIn("cupom", r.json()["erros"])
