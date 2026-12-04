"""Cobranças de cada pedido, em qualquer gateway (Mercado Pago, Asaas…).

Um pedido pode ter mais de uma cobrança (ex.: a primeira expirou e a cliente
pediu outra). O pedido vira "pago" quando uma delas é aprovada.
"""
from django.db import models


class Pagamento(models.Model):
    class Status(models.TextChoices):
        PENDENTE = "pendente", "Aguardando pagamento"
        APROVADO = "aprovado", "Aprovado"
        RECUSADO = "recusado", "Recusado"
        EXPIRADO = "expirado", "Expirado"
        CANCELADO = "cancelado", "Cancelado"
        ESTORNADO = "estornado", "Estornado / devolvido"

    pedido = models.ForeignKey("pedidos.Pedido", on_delete=models.PROTECT, related_name="pagamentos")
    gateway = models.CharField(max_length=20)
    id_externo = models.CharField("id no gateway", max_length=80, blank=True, db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDENTE)
    status_gateway = models.CharField("status no gateway", max_length=40, blank=True)
    metodo = models.CharField("forma", max_length=30, blank=True, help_text="pix, cartão, boleto…")
    valor = models.DecimalField(max_digits=9, decimal_places=2)
    url_pagamento = models.URLField("link de pagamento", max_length=500, blank=True)
    expira_em = models.DateTimeField(null=True, blank=True)
    pago_em = models.DateTimeField(null=True, blank=True)
    problema = models.CharField(
        max_length=200, blank=True, help_text="Ex.: pago depois que o pedido foi cancelado."
    )
    ultima_resposta = models.JSONField(default=dict, blank=True, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "pagamento"
        verbose_name_plural = "pagamentos"

    def __str__(self):
        return f"{self.pedido.codigo} · {self.get_status_display()} · {self.gateway}"
