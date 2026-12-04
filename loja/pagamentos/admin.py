from django.contrib import admin
from django.utils.html import format_html

from unfold.admin import ModelAdmin
from unfold.decorators import display

from .models import Pagamento


@admin.register(Pagamento)
class PagamentoAdmin(ModelAdmin):
    list_display = ["pedido", "criado_em", "gateway", "metodo", "valor", "status_fmt", "problema"]
    list_filter = ["status", "gateway", "metodo"]
    search_fields = ["id_externo", "pedido__nome", "pedido__id"]
    readonly_fields = [f.name for f in Pagamento._meta.fields] + ["ultima_resposta", "abrir"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @display(
        description="status",
        label={"pendente": "warning", "aprovado": "success", "recusado": "danger", "expirado": "danger",
               "cancelado": "danger", "estornado": "danger"},
    )
    def status_fmt(self, obj):
        return obj.status, obj.get_status_display()

    @display(description="link")
    def abrir(self, obj):
        return format_html('<a href="{}" target="_blank">abrir</a>', obj.url_pagamento) if obj.url_pagamento else "—"
