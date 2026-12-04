"""Pedidos da loja.

O pedido guarda uma "foto" de tudo no momento da compra (nome da peça,
preço, frete). Se a dona mudar o preço amanhã, o pedido de hoje não muda.
"""
import uuid
from decimal import Decimal

from django.core.validators import RegexValidator
from django.db import models


class ConfiguracaoLoja(models.Model):
    """Configuração única da loja, editável no painel."""

    whatsapp = models.CharField(
        "WhatsApp da loja",
        max_length=13,
        default="5592900000000",
        validators=[RegexValidator(r"^55\d{10,11}$", "Formato 55 + DDD + número, só números.")],
        help_text="Confirmar com a loja (o da bio do Instagram tem DDD 69).",
    )
    instagram = models.CharField(max_length=40, default="lojademo", help_text="Só o @, sem o símbolo.")
    bio = models.CharField(max_length=80, default="loja on-line | manaus, am", help_text="Frase curta do topo e do rodapé.")
    atendimento_texto = models.CharField(
        "horário de atendimento", max_length=60, default="seg. a sex., 10h às 18h"
    )
    atendimento_dias = models.CharField(
        "dias de atendimento",
        max_length=20,
        default="1,2,3,4,5",
        help_text="0 = domingo, 1 = segunda … 6 = sábado, separados por vírgula.",
    )
    atendimento_abre = models.PositiveSmallIntegerField("abre (hora)", default=10)
    atendimento_fecha = models.PositiveSmallIntegerField("fecha (hora)", default=18)
    parcelas_sem_juros = models.PositiveSmallIntegerField(
        "parcelas sem juros",
        default=0,
        help_text="0 ou 1 = não mostra parcelamento. Só mude depois de definir a forma de pagamento.",
    )
    politica_trocas = models.TextField(
        "trocas e devoluções",
        blank=True,
        help_text="Página /trocas, link no rodapé e resumo em cada peça. Vazio = não mostra. Linhas em branco separam parágrafos.",
    )
    politica_privacidade = models.TextField(
        "política de privacidade",
        blank=True,
        help_text="Página /privacidade, link no rodapé e no fechamento do pedido. Vazio = não mostra.",
    )
    identificacao = models.CharField(
        "identificação da empresa",
        max_length=200,
        blank=True,
        help_text="Razão social ou nome do responsável · CNPJ ou CPF · endereço. Obrigatório no rodapé (Decreto 7.962/2013).",
    )
    email_avisos = models.EmailField(
        "e-mail para avisos",
        blank=True,
        help_text="Recebe aviso de pedido novo e de pagamento confirmado. Vazio = sem aviso.",
    )
    meta_pixel_id = models.CharField(
        "ID do Pixel do Meta", max_length=30, blank=True, help_text="Só números. Vazio = desligado."
    )
    ga4_id = models.CharField(
        "ID do Google Analytics 4", max_length=30, blank=True, help_text="Formato G-XXXXXXX. Vazio = desligado."
    )
    pos_venda_dias = models.PositiveSmallIntegerField(
        "dias até o e-mail de pós-venda", default=7, help_text="Depois de entregue. 0 = não manda."
    )
    cupom_pos_venda = models.CharField(
        "cupom do pós-venda", max_length=30, blank=True, help_text="Código oferecido no e-mail de pós-venda (opcional)."
    )
    embalagem_presente_ativa = models.BooleanField("oferece embalagem de presente", default=True)
    embalagem_presente_preco = models.DecimalField(
        "preço da embalagem de presente",
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Vazio = valor a combinar (não soma no total).",
    )
    reserva_horas = models.PositiveSmallIntegerField(
        "horas de reserva",
        default=24,
        help_text="Tempo que as peças ficam separadas esperando o pagamento.",
    )

    class Meta:
        verbose_name = "configuração da loja"
        verbose_name_plural = "configuração da loja"

    def __str__(self):
        return "Configuração da loja"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def atual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Cupom(models.Model):
    class Tipo(models.TextChoices):
        PERCENTUAL = "percentual", "% de desconto nas peças"
        VALOR = "valor", "R$ de desconto nas peças"
        FRETE = "frete", "Frete grátis"

    codigo = models.CharField(
        "código", max_length=30, unique=True, help_text="O que a cliente digita. Ex.: BEMVINDA10. Sem espaços."
    )
    descricao = models.CharField("descrição interna", max_length=120, blank=True, help_text="Ex.: campanha de Natal no Instagram.")
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.PERCENTUAL)
    valor = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0"), help_text="10 = 10% ou R$ 10,00. Ignorado no frete grátis."
    )
    minimo = models.DecimalField(
        "pedido mínimo", max_digits=8, decimal_places=2, null=True, blank=True, help_text="Valor mínimo em peças."
    )
    inicio = models.DateTimeField("vale a partir de", null=True, blank=True)
    fim = models.DateTimeField("vale até", null=True, blank=True)
    limite_usos = models.PositiveIntegerField("limite de usos", null=True, blank=True, help_text="Vazio = sem limite.")
    um_por_cliente = models.BooleanField("um uso por cliente", default=False, help_text="Conta pelo WhatsApp.")
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "cupom"
        verbose_name_plural = "cupons"

    def __str__(self):
        return self.codigo

    def save(self, *args, **kwargs):
        self.codigo = "".join(self.codigo.split()).upper()
        super().save(*args, **kwargs)

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.tipo == self.Tipo.PERCENTUAL and not (0 < self.valor <= 100):
            raise ValidationError({"valor": "Porcentagem entre 1 e 100."})
        if self.tipo == self.Tipo.VALOR and self.valor <= 0:
            raise ValidationError({"valor": "Informe o valor do desconto."})
        if self.inicio and self.fim and self.fim <= self.inicio:
            raise ValidationError({"fim": "A data final precisa ser depois da inicial."})

    @property
    def usos(self):
        return self.pedidos.exclude(status=Pedido.Status.CANCELADO).count()


class Pedido(models.Model):
    class Status(models.TextChoices):
        AGUARDANDO = "aguardando", "Aguardando pagamento"
        PAGO = "pago", "Pago"
        ENVIADO = "enviado", "Enviado"
        ENTREGUE = "entregue", "Entregue"
        CANCELADO = "cancelado", "Cancelado"

    chave = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.AGUARDANDO)

    # cliente
    nome = models.CharField(max_length=120)
    whatsapp = models.CharField("WhatsApp", max_length=13, help_text="55 + DDD + número.")
    email = models.EmailField("e-mail", blank=True)
    cpf = models.CharField("CPF", max_length=11, blank=True, help_text="Só quando o gateway de pagamento exige.")

    # endereço (vazio em retirada)
    cep = models.CharField("CEP", max_length=8)
    rua = models.CharField(max_length=160, blank=True)
    numero_endereco = models.CharField("número", max_length=20, blank=True)
    complemento = models.CharField(max_length=80, blank=True)
    bairro = models.CharField(max_length=80, blank=True)
    cidade = models.CharField(max_length=80, blank=True)
    uf = models.CharField("UF", max_length=2, blank=True)

    # entrega escolhida (copiada da cotação feita no servidor)
    entrega_codigo = models.CharField(max_length=30)
    entrega_nome = models.CharField("entrega", max_length=80)
    entrega_prazo = models.CharField("prazo", max_length=60, blank=True)
    entrega_a_combinar = models.BooleanField(default=False)

    # presente
    embalagem_presente = models.BooleanField(default=False)
    mensagem_presente = models.CharField("mensagem do cartão", max_length=300, blank=True)
    presente_a_combinar = models.BooleanField(default=False)

    observacao = models.CharField("observação", max_length=300, blank=True)

    # de onde veio a venda (UTM do link que trouxe a cliente)
    origem = models.CharField("origem", max_length=60, blank=True, help_text="utm_source: instagram, facebook, google…")
    midia = models.CharField("mídia", max_length=60, blank=True, help_text="utm_medium: bio, story, anuncio…")
    campanha = models.CharField(max_length=100, blank=True, help_text="utm_campaign")

    subtotal = models.DecimalField(max_digits=9, decimal_places=2)
    frete = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    valor_presente = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    desconto = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    cupom = models.ForeignKey(Cupom, on_delete=models.PROTECT, null=True, blank=True, related_name="pedidos")
    cupom_codigo = models.CharField("cupom", max_length=30, blank=True)
    total = models.DecimalField(max_digits=9, decimal_places=2)

    reserva_ate = models.DateTimeField("reservado até", null=True, blank=True)
    pago_em = models.DateTimeField(null=True, blank=True)
    entregue_em = models.DateTimeField(null=True, blank=True)
    lembrete_pagamento_em = models.DateTimeField(null=True, blank=True, editable=False)
    pos_venda_em = models.DateTimeField(null=True, blank=True, editable=False)
    codigo_rastreio = models.CharField("código de rastreio", max_length=40, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"
        indexes = [models.Index(fields=["status", "reserva_ate"])]

    def __str__(self):
        return self.codigo

    @property
    def codigo(self):
        return f"RHB-{self.pk:04d}" if self.pk else "RHB-novo"


class ItemPedido(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="itens")
    variacao = models.ForeignKey(
        "catalogo.Variacao", on_delete=models.SET_NULL, null=True, related_name="itens_pedido"
    )
    produto_nome = models.CharField("peça", max_length=120)
    variacao_nome = models.CharField("variação", max_length=40)
    sku = models.CharField("SKU", max_length=60)
    preco_unitario = models.DecimalField("preço", max_digits=8, decimal_places=2)
    quantidade = models.PositiveSmallIntegerField()

    class Meta:
        verbose_name = "item"
        verbose_name_plural = "itens"

    def __str__(self):
        return f"{self.quantidade}× {self.produto_nome}"

    @property
    def total(self):
        return self.preco_unitario * self.quantidade
