"""Opções de entrega que a própria loja faz (sem transportadora).

Ex.: motoboy em Manaus, retirada combinada. Valem para uma faixa de CEP.
Correios e transportadoras vêm do Melhor Envio (frete/melhor_envio.py).
"""
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

cep_valido = RegexValidator(r"^\d{8}$", "CEP com 8 números, sem traço.")


class EntregaLocal(models.Model):
    nome = models.CharField(max_length=60, help_text='Ex.: "Motoboy em Manaus".')
    descricao = models.CharField(
        "descrição", max_length=160, blank=True, help_text="Aparece embaixo do nome no checkout."
    )
    preco = models.DecimalField(
        "preço",
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="0 = grátis. Vazio = 'valor a combinar' (a cliente combina no WhatsApp).",
    )
    gratis_acima_de = models.DecimalField(
        "grátis acima de",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Opcional. Pedido com valor igual ou maior que este não paga essa entrega.",
    )
    prazo = models.CharField(max_length=60, blank=True, help_text='Ex.: "no mesmo dia útil", "1 a 2 dias úteis".')
    prazo_dias = models.PositiveSmallIntegerField(
        "prazo em dias", default=1, help_text="Usado para ordenar as opções."
    )
    cep_inicio = models.CharField("CEP inicial", max_length=8, validators=[cep_valido], default="69000000")
    cep_fim = models.CharField("CEP final", max_length=8, validators=[cep_valido], default="69099999")
    pede_endereco = models.BooleanField(
        "pede endereço", default=True, help_text="Desmarque para retirada (a cliente não informa endereço)."
    )
    ativa = models.BooleanField(default=False)
    ordem = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordem", "nome"]
        verbose_name = "entrega própria"
        verbose_name_plural = "entregas próprias"

    def __str__(self):
        return self.nome

    def clean(self):
        if self.cep_inicio and self.cep_fim and self.cep_inicio > self.cep_fim:
            raise ValidationError({"cep_fim": "O CEP final precisa ser maior que o inicial."})

    def atende(self, cep):
        return self.cep_inicio <= cep <= self.cep_fim

    def preco_para(self, subtotal):
        if self.preco is None:
            return None
        if self.gratis_acima_de is not None and subtotal >= self.gratis_acima_de:
            return self.preco * 0
        return self.preco
