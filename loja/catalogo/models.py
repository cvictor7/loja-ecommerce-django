"""Catálogo da Loja Demo: categorias, produtos, variações (aro/tamanho), fotos e estoque.

Regra principal: o estoque mora na Variacao. Um anel com aros 12, 14 e 16
tem três variações, cada uma com a sua quantidade. Peça sem tamanho tem
uma única variação chamada "Único".
"""
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from django.urls import reverse


class Categoria(models.Model):
    nome = models.CharField(max_length=60)
    slug = models.SlugField("endereço na loja", max_length=60, unique=True,
                            help_text="Preenche sozinho com o nome. Ex.: aneis vira lojademo.com.br/c/aneis.")
    ordem = models.PositiveSmallIntegerField(default=0, help_text="Menor aparece primeiro no site.")
    ativa = models.BooleanField(default=True)

    # Pacote padrão para cálculo de frete (o produto pode sobrescrever).
    peso_g = models.PositiveIntegerField("peso do pacote (g)", default=100)
    altura_cm = models.PositiveSmallIntegerField("altura (cm)", default=4)
    largura_cm = models.PositiveSmallIntegerField("largura (cm)", default=12)
    comprimento_cm = models.PositiveSmallIntegerField("comprimento (cm)", default=16)

    class Meta:
        ordering = ["ordem", "nome"]
        verbose_name = "categoria"
        verbose_name_plural = "categorias"

    def __str__(self):
        return self.nome


class Produto(models.Model):
    class Acabamento(models.TextChoices):
        NENHUM = "", "—"
        DOURADO = "dourado", "Dourado"
        PRATEADO = "prateado", "Prateado"

    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="produtos")
    nome = models.CharField(max_length=120)
    slug = models.SlugField("endereço na loja", max_length=140, unique=True,
                            help_text="Preenche sozinho com o nome. Ex.: anel-coracao vira lojademo.com.br/p/anel-coracao. Depois que a peça estiver no ar, evite mudar: links já compartilhados param de funcionar.")
    descricao = models.TextField("descrição", blank=True)
    material = models.CharField(max_length=120, blank=True, help_text="Ex.: banho de ouro 18k, prata 925.")
    acabamento = models.CharField(max_length=12, choices=Acabamento.choices, blank=True, default="")
    preco = models.DecimalField(
        "preço",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Vazio = sob consulta: a peça aparece no site com 'consultar no WhatsApp', sem botão de compra.",
    )
    preco_de = models.DecimalField(
        "preço antigo (de)",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Opcional. Se maior que o preço, o site mostra 'de R$ X por R$ Y'.",
    )
    visivel = models.BooleanField("visível no site", default=False)
    destaque = models.BooleanField(default=False, help_text="Aparece na página inicial.")
    combina_com = models.ManyToManyField(
        "self",
        blank=True,
        symmetrical=True,
        verbose_name="combina com",
        help_text="Peças sugeridas no 'combine com'.",
    )
    nome_provisorio = models.BooleanField(
        "nome provisório",
        default=False,
        help_text="Marcado = nome criado a partir da foto, falta confirmar com a loja.",
    )
    foto_baixa_qualidade = models.BooleanField(
        "foto de baixa qualidade",
        default=False, help_text="Marcado = precisa de foto nova antes de publicar."
    )
    peso_g = models.PositiveIntegerField(
        "peso do pacote (g)", null=True, blank=True, help_text="Vazio = usa o padrão da categoria."
    )
    altura_cm = models.PositiveSmallIntegerField("altura (cm)", null=True, blank=True)
    largura_cm = models.PositiveSmallIntegerField("largura (cm)", null=True, blank=True)
    comprimento_cm = models.PositiveSmallIntegerField("comprimento (cm)", null=True, blank=True)
    codigo_prototipo = models.CharField(
        "código no protótipo",
        max_length=60, blank=True, editable=False, help_text="Id do item no protótipo (importação)."
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["categoria__ordem", "nome"]
        verbose_name = "produto"
        verbose_name_plural = "produtos"

    def __str__(self):
        return self.nome

    def clean(self):
        erros = {}
        if self.preco_de is not None and self.preco is not None and self.preco_de <= self.preco:
            erros["preco_de"] = "O preço antigo precisa ser maior que o preço atual."
        if erros:
            raise ValidationError(erros)

    def get_absolute_url(self):
        return reverse("catalogo:produto_json", args=[self.slug])

    @property
    def estoque_total(self):
        if hasattr(self, "_estoque_total"):
            return self._estoque_total or 0
        return self.variacoes.filter(ativa=True).aggregate(t=Sum("estoque"))["t"] or 0

    @property
    def disponivel(self):
        return self.visivel and self.estoque_total > 0

    @property
    def pacote(self):
        """Medidas para frete: as do produto ou, se vazias, as da categoria."""
        cat = self.categoria
        return {
            "peso_g": self.peso_g or cat.peso_g,
            "altura_cm": self.altura_cm or cat.altura_cm,
            "largura_cm": self.largura_cm or cat.largura_cm,
            "comprimento_cm": self.comprimento_cm or cat.comprimento_cm,
        }

    @property
    def capa(self):
        imagem = self.imagens.first()
        return imagem.arquivo if imagem else None


class Variacao(models.Model):
    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, related_name="variacoes")
    nome = models.CharField(max_length=40, help_text='Ex.: "Aro 16", "M", "Único".')
    sku = models.CharField("SKU", max_length=60, unique=True, help_text="Código interno único.")
    estoque = models.PositiveIntegerField(
        default=0, editable=False, help_text="Muda só por movimentação de estoque."
    )
    preco = models.DecimalField(
        "preço próprio",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Vazio = usa o preço do produto.",
    )
    ordem = models.PositiveSmallIntegerField(default=0)
    ativa = models.BooleanField(default=True)

    class Meta:
        ordering = ["produto", "ordem", "nome"]
        verbose_name = "variação"
        verbose_name_plural = "variações"
        constraints = [
            models.UniqueConstraint(fields=["produto", "nome"], name="variacao_nome_unico_por_produto"),
        ]

    def __str__(self):
        return f"{self.produto.nome} · {self.nome}"

    @property
    def preco_final(self):
        return self.preco if self.preco is not None else self.produto.preco


def caminho_imagem(instancia, arquivo):
    return f"produtos/{instancia.produto.slug}/{arquivo}"


class ImagemProduto(models.Model):
    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, related_name="imagens")
    arquivo = models.ImageField(upload_to=caminho_imagem)
    texto_alternativo = models.CharField(
        max_length=160, blank=True, help_text="Descrição da foto para leitores de tela e Google."
    )
    ordem = models.PositiveSmallIntegerField(default=0, help_text="A primeira é a capa.")
    arquivo_jpg = models.ImageField(
        "cópia JPG",
        upload_to=caminho_imagem,
        blank=True,
        editable=False,
        help_text="Gerada sozinha. Usada no catálogo do Instagram e na prévia de link do WhatsApp.",
    )

    class Meta:
        ordering = ["ordem", "id"]
        verbose_name = "foto"
        verbose_name_plural = "fotos"

    def __str__(self):
        return f"Foto {self.ordem} · {self.produto.nome}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.arquivo and (
            not self.arquivo_jpg or not Path(self.arquivo_jpg.name).stem.startswith(Path(self.arquivo.name).stem)
        ):
            from .imagens import gerar_jpg

            gerar_jpg(self)

    @property
    def url_compartilhar(self):
        """JPG quando existir (Meta e WhatsApp), senão o arquivo original."""
        return (self.arquivo_jpg or self.arquivo).url


class MovimentoEstoque(models.Model):
    """Histórico de tudo que entrou e saiu. Nunca se edita; corrige com outro movimento."""

    class Motivo(models.TextChoices):
        ENTRADA = "entrada", "Entrada (chegou mercadoria)"
        VENDA = "venda", "Venda"
        DEVOLUCAO = "devolucao", "Devolução / troca"
        CANCELAMENTO = "cancelamento", "Pedido cancelado (volta ao estoque)"
        AJUSTE = "ajuste", "Ajuste (contagem, perda, brinde)"

    variacao = models.ForeignKey(Variacao, on_delete=models.PROTECT, related_name="movimentos")
    quantidade = models.IntegerField(help_text="Positivo entra, negativo sai.")
    motivo = models.CharField(max_length=12, choices=Motivo.choices)
    observacao = models.CharField("observação", max_length=200, blank=True)
    saldo_apos = models.PositiveIntegerField("saldo depois", editable=False)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, editable=False
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criado_em", "-id"]
        verbose_name = "movimento de estoque"
        verbose_name_plural = "movimentos de estoque"

    def __str__(self):
        sinal = "+" if self.quantidade > 0 else ""
        return f"{self.variacao} {sinal}{self.quantidade} ({self.get_motivo_display()})"


class AvisoEstoque(models.Model):
    """'Avise-me quando chegar': e-mail de quem quer uma peça esgotada."""

    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, related_name="avisos")
    email = models.EmailField("e-mail")
    criado_em = models.DateTimeField(auto_now_add=True)
    avisado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "avise-me"
        verbose_name_plural = "avise-me (peças esgotadas)"
        constraints = [
            models.UniqueConstraint(
                fields=["produto", "email"], condition=models.Q(avisado_em__isnull=True), name="aviso_unico_pendente"
            )
        ]

    def __str__(self):
        return f"{self.email} · {self.produto}"
