from urllib.parse import quote

from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.utils.html import format_html

from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action, display

from pagamentos.models import Pagamento

from . import servicos
from .models import ConfiguracaoLoja, Cupom, ItemPedido, Pedido


@admin.register(ConfiguracaoLoja)
class ConfiguracaoLojaAdmin(ModelAdmin):
    fieldsets = [
        ("Contato", {"fields": ["whatsapp", "instagram", "bio", "email_avisos"]}),
        (
            "Atendimento",
            {"fields": ["atendimento_texto", "atendimento_dias", ("atendimento_abre", "atendimento_fecha")]},
        ),
        ("Vitrine", {"fields": ["parcelas_sem_juros", "identificacao"]}),
        ("Medição de anúncios", {"fields": ["meta_pixel_id", "ga4_id"],
                                 "description": "Só carregam depois que a visitante aceita o aviso de cookies."}),
        ("Pós-venda", {"fields": ["pos_venda_dias", "cupom_pos_venda"]}),
        ("Políticas", {"fields": ["politica_trocas", "politica_privacidade"]}),
        ("Presente", {"fields": ["embalagem_presente_ativa", "embalagem_presente_preco"]}),
        ("Pedidos", {"fields": ["reserva_horas"]}),
    ]

    def has_add_permission(self, request):
        return False

    def changelist_view(self, request, extra_context=None):
        # Só existe uma configuração: abre direto nela.
        config = ConfiguracaoLoja.atual()
        return redirect("admin:pedidos_configuracaoloja_change", config.pk)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Cupom)
class CupomAdmin(ModelAdmin):
    list_display = ["codigo", "tipo", "valor", "minimo", "validade", "usos_fmt", "ativo"]
    list_filter = ["ativo", "tipo"]
    search_fields = ["codigo", "descricao"]
    list_editable = ["ativo"]
    fieldsets = [
        (None, {"fields": ["codigo", "descricao", "ativo"]}),
        ("Desconto", {"fields": ["tipo", "valor", "minimo"]}),
        ("Regras", {"fields": [("inicio", "fim"), "limite_usos", "um_por_cliente"]}),
    ]

    @display(description="validade")
    def validade(self, obj):
        if not obj.inicio and not obj.fim:
            return "sem prazo"
        ini = obj.inicio.strftime("%d/%m") if obj.inicio else "…"
        fim = obj.fim.strftime("%d/%m/%Y") if obj.fim else "…"
        return f"{ini} a {fim}"

    @display(description="usos")
    def usos_fmt(self, obj):
        return f"{obj.usos}/{obj.limite_usos}" if obj.limite_usos else obj.usos


class ItemInline(TabularInline):
    model = ItemPedido
    extra = 0
    can_delete = False
    fields = ["produto_nome", "variacao_nome", "sku", "quantidade", "preco_unitario", "total_item"]
    readonly_fields = fields

    @display(description="total")
    def total_item(self, obj):
        return obj.total

    def has_add_permission(self, request, obj=None):
        return False


class PagamentoInline(TabularInline):
    model = Pagamento
    extra = 0
    can_delete = False
    fields = ["criado_em", "gateway", "metodo", "valor", "status", "problema", "link"]
    readonly_fields = fields
    verbose_name_plural = "pagamentos on-line"

    @display(description="link")
    def link(self, obj):
        return format_html('<a href="{}" target="_blank">abrir</a>', obj.url_pagamento) if obj.url_pagamento else "—"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Pedido)
class PedidoAdmin(ModelAdmin):
    list_display = ["codigo_fmt", "criado_em", "nome", "status_fmt", "total", "entrega_nome", "falar"]
    list_filter = ["status", "origem", "entrega_nome", "embalagem_presente"]
    search_fields = ["id", "nome", "whatsapp", "email", "itens__sku", "codigo_rastreio"]
    date_hierarchy = "criado_em"
    inlines = [ItemInline, PagamentoInline]
    actions = ["marcar_pago", "marcar_enviado", "marcar_entregue", "cancelar"]
    readonly_fields = [
        "codigo_fmt", "status", "nome", "whatsapp", "email", "cpf", "cep", "rua", "numero_endereco", "complemento",
        "bairro", "cidade", "uf", "entrega_nome", "entrega_prazo", "entrega_a_combinar", "embalagem_presente",
        "mensagem_presente", "presente_a_combinar", "observacao", "subtotal", "frete", "valor_presente",
        "desconto", "cupom_codigo", "total", "reserva_ate", "criado_em", "falar", "origem", "midia", "campanha",
    ]
    fieldsets = [
        (None, {"fields": ["codigo_fmt", "status", "reserva_ate", "criado_em"]}),
        ("Cliente", {"fields": ["nome", "whatsapp", "falar", "email", "cpf"]}),
        ("Entrega", {"fields": [
            "entrega_nome", "entrega_prazo", "entrega_a_combinar", "cep", "rua", "numero_endereco",
            "complemento", "bairro", "cidade", "uf", "codigo_rastreio",
        ]}),
        ("Presente", {"fields": ["embalagem_presente", "presente_a_combinar", "mensagem_presente"]}),
        ("Valores", {"fields": ["subtotal", "frete", "valor_presente", "cupom_codigo", "desconto", "total"]}),
        ("Observação", {"fields": ["observacao"]}),
        ("Origem da venda", {"fields": ["origem", "midia", "campanha"]}),
    ]

    def has_add_permission(self, request):
        return False  # pedido nasce no site (ou, no futuro, pelo bot)

    def has_delete_permission(self, request, obj=None):
        return False  # cancela em vez de apagar

    @display(description="pedido", ordering="id")
    def codigo_fmt(self, obj):
        return obj.codigo

    @display(
        description="status",
        label={
            Pedido.Status.AGUARDANDO: "warning",
            Pedido.Status.PAGO: "info",
            Pedido.Status.ENVIADO: "info",
            Pedido.Status.ENTREGUE: "success",
            Pedido.Status.CANCELADO: "danger",
        },
    )
    def status_fmt(self, obj):
        return obj.status, obj.get_status_display()

    @display(description="WhatsApp")
    def falar(self, obj):
        texto = quote(f"Oi, {obj.nome.split()[0]}! Aqui é da Loja Demo, sobre o pedido {obj.codigo}.")
        return format_html('<a href="https://wa.me/{}?text={}" target="_blank">conversar</a>', obj.whatsapp, texto)

    def _mudar(self, request, queryset, novo):
        ok = 0
        for pedido in queryset:
            try:
                servicos.mudar_status(pedido.pk, novo)
                ok += 1
            except ValidationError as erro:
                self.message_user(request, " ".join(erro.messages), messages.WARNING)
        if ok:
            self.message_user(request, f"{ok} pedido(s) atualizados.", messages.SUCCESS)

    @action(description="Marcar como pago")
    def marcar_pago(self, request, queryset):
        self._mudar(request, queryset, Pedido.Status.PAGO)

    @action(description="Marcar como enviado")
    def marcar_enviado(self, request, queryset):
        self._mudar(request, queryset, Pedido.Status.ENVIADO)

    @action(description="Marcar como entregue")
    def marcar_entregue(self, request, queryset):
        self._mudar(request, queryset, Pedido.Status.ENTREGUE)

    @action(description="Cancelar e devolver ao estoque")
    def cancelar(self, request, queryset):
        ok = 0
        for pedido in queryset:
            try:
                servicos.cancelar_pedido(pedido.pk, motivo="cancelado no painel", usuario=request.user)
                ok += 1
            except ValidationError as erro:
                self.message_user(request, " ".join(erro.messages), messages.WARNING)
        if ok:
            self.message_user(request, f"{ok} pedido(s) cancelados; peças de volta ao estoque.", messages.SUCCESS)


# ---------- acessos (usuários) com o mesmo visual do painel ----------
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin  # noqa: E402
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin  # noqa: E402
from django.contrib.auth.models import Group, User  # noqa: E402
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm  # noqa: E402

admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UsuarioAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm


@admin.register(Group)
class GrupoAdmin(BaseGroupAdmin, ModelAdmin):
    pass
