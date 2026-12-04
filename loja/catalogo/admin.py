"""Painel da loja (Django Admin com o tema Unfold)."""
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db.models import Q, Sum
from django.urls import reverse
from django.utils.html import format_html

from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action, display

from .models import AvisoEstoque, Categoria, ImagemProduto, MovimentoEstoque, Produto, Variacao
from .servicos import movimentar_estoque


@admin.register(Categoria)
class CategoriaAdmin(ModelAdmin):
    list_display = ["nome", "slug", "ordem", "ativa", "qtd_produtos"]
    fieldsets = [
        (None, {"fields": ["nome", "slug", "ordem", "ativa"]}),
        (
            "Pacote padrão para frete",
            {"fields": [("peso_g", "altura_cm", "largura_cm", "comprimento_cm")]},
        ),
    ]
    list_editable = ["ordem", "ativa"]
    prepopulated_fields = {"slug": ["nome"]}

    @display(description="produtos")
    def qtd_produtos(self, obj):
        return obj.produtos.count()


class VariacaoInline(TabularInline):
    model = Variacao
    extra = 0
    fields = ["nome", "sku", "preco", "ordem", "ativa", "estoque", "botao_estoque"]
    readonly_fields = ["estoque", "botao_estoque"]

    @display(description="")
    def botao_estoque(self, obj):
        if not obj.pk:
            return "salve primeiro"
        url = reverse("admin:catalogo_movimentoestoque_add") + f"?variacao={obj.pk}"
        return format_html('<a href="{}">mexer no estoque</a>', url)


class ImagemInline(TabularInline):
    model = ImagemProduto
    extra = 0
    fields = ["miniatura", "arquivo", "texto_alternativo", "ordem"]
    readonly_fields = ["miniatura"]

    @display(description="foto")
    def miniatura(self, obj):
        if obj.pk and obj.arquivo:
            return format_html(
                '<img src="{}" style="width:56px;height:56px;object-fit:cover;border-radius:4px">',
                obj.arquivo.url,
            )
        return "—"


@admin.register(Produto)
class ProdutoAdmin(ModelAdmin):
    list_display = [
        "miniatura",
        "nome",
        "categoria",
        "preco",
        "estoque",
        "visivel",
        "pendencias",
    ]
    list_display_links = ["miniatura", "nome"]
    list_filter = ["categoria", "visivel", "acabamento", "nome_provisorio", "foto_baixa_qualidade", "destaque"]
    search_fields = ["nome", "slug", "variacoes__sku", "codigo_prototipo"]
    prepopulated_fields = {"slug": ["nome"]}
    autocomplete_fields = ["combina_com"]
    inlines = [VariacaoInline, ImagemInline]
    actions = ["tornar_visivel", "ocultar"]
    list_per_page = 50
    fieldsets = [
        (None, {"fields": ["categoria", "nome", "slug", "descricao"]}),
        ("Preço", {"fields": ["preco", "preco_de"]}),
        ("Detalhes", {"fields": ["material", "acabamento", "combina_com"]}),
        ("Publicação", {"fields": ["visivel", "destaque"]}),
        (
            "Pacote para frete",
            {
                "fields": [("peso_g", "altura_cm", "largura_cm", "comprimento_cm")],
                "description": "Deixe vazio para usar o padrão da categoria.",
            },
        ),
        ("Pendências", {"fields": ["nome_provisorio", "foto_baixa_qualidade", "codigo_prototipo"]}),
    ]
    readonly_fields = ["codigo_prototipo"]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("categoria")
            .prefetch_related("imagens")
            .annotate(_estoque_total=Sum("variacoes__estoque", filter=Q(variacoes__ativa=True)))
        )

    @display(description="")
    def miniatura(self, obj):
        capa = obj.capa
        if capa:
            return format_html(
                '<img src="{}" style="width:44px;height:44px;object-fit:cover;border-radius:4px">', capa.url
            )
        return "—"

    @display(description="estoque", ordering="_estoque_total")
    def estoque(self, obj):
        return obj.estoque_total

    @display(description="falta")
    def pendencias(self, obj):
        itens = []
        if obj.preco is None:
            itens.append("preço (sob consulta)")
        if obj.nome_provisorio:
            itens.append("nome")
        if obj.foto_baixa_qualidade:
            itens.append("foto")
        if obj.estoque_total == 0:
            itens.append("estoque")
        return ", ".join(itens) or "ok"

    @action(description="Deixar visível no site")
    def tornar_visivel(self, request, queryset):
        sem_preco = queryset.filter(preco__isnull=True).count()
        n = queryset.update(visivel=True)
        self.message_user(request, f"{n} produto(s) visíveis.", messages.SUCCESS)
        if sem_preco:
            self.message_user(
                request, f"{sem_preco} sem preço: aparecem como 'sob consulta', sem botão de compra.", messages.INFO
            )

    @action(description="Ocultar do site")
    def ocultar(self, request, queryset):
        n = queryset.update(visivel=False)
        self.message_user(request, f"{n} produto(s) ocultos.", messages.SUCCESS)


@admin.register(Variacao)
class VariacaoAdmin(ModelAdmin):
    list_display = ["produto", "nome", "sku", "estoque", "preco_final", "ativa"]
    list_filter = ["ativa", "produto__categoria"]
    search_fields = ["sku", "nome", "produto__nome"]
    autocomplete_fields = ["produto"]
    readonly_fields = ["estoque"]


class MovimentoForm(forms.ModelForm):
    class Meta:
        model = MovimentoEstoque
        fields = ["variacao", "motivo", "quantidade", "observacao"]
        help_texts = {
            "quantidade": "Entrada/devolução: número positivo. Venda: negativo. Ajuste: os dois.",
        }

    def clean(self):
        dados = super().clean()
        variacao, quantidade, motivo = dados.get("variacao"), dados.get("quantidade"), dados.get("motivo")
        if variacao is None or quantidade is None or not motivo:
            return dados
        if quantidade == 0:
            raise ValidationError({"quantidade": "Não pode ser zero."})
        if motivo == MovimentoEstoque.Motivo.VENDA and quantidade > 0:
            raise ValidationError({"quantidade": "Venda tira do estoque: use número negativo."})
        if motivo in (
            MovimentoEstoque.Motivo.ENTRADA,
            MovimentoEstoque.Motivo.DEVOLUCAO,
            MovimentoEstoque.Motivo.CANCELAMENTO,
        ) and quantidade < 0:
            raise ValidationError({"quantidade": "Entrada e devolução somam: use número positivo."})
        if variacao.estoque + quantidade < 0:
            raise ValidationError({"quantidade": f"Só tem {variacao.estoque} em estoque."})
        return dados


@admin.register(MovimentoEstoque)
class MovimentoEstoqueAdmin(ModelAdmin):
    form = MovimentoForm
    list_display = ["criado_em", "variacao", "quantidade_fmt", "motivo", "saldo_apos", "criado_por", "observacao"]
    list_filter = ["motivo", "variacao__produto__categoria"]
    search_fields = ["variacao__sku", "variacao__produto__nome", "observacao"]
    autocomplete_fields = ["variacao"]
    date_hierarchy = "criado_em"

    @display(description="qtd")
    def quantidade_fmt(self, obj):
        return f"+{obj.quantidade}" if obj.quantidade > 0 else str(obj.quantidade)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        criado = movimentar_estoque(
            variacao_id=obj.variacao_id,
            quantidade=obj.quantidade,
            motivo=obj.motivo,
            observacao=obj.observacao,
            usuario=request.user,
        )
        obj.pk = criado.pk
        obj.saldo_apos = criado.saldo_apos
        obj.criado_em = criado.criado_em


@admin.register(AvisoEstoque)
class AvisoEstoqueAdmin(ModelAdmin):
    list_display = ["produto", "email", "criado_em", "avisado_em"]
    list_filter = [("avisado_em", admin.EmptyFieldListFilter), "produto__categoria"]
    search_fields = ["email", "produto__nome"]
    readonly_fields = ["produto", "email", "criado_em", "avisado_em"]

    def has_add_permission(self, request):
        return False
