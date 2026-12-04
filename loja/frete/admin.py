from django.contrib import admin

from unfold.admin import ModelAdmin
from unfold.decorators import display

from . import melhor_envio
from .models import EntregaLocal


@admin.register(EntregaLocal)
class EntregaLocalAdmin(ModelAdmin):
    list_display = ["nome", "preco_fmt", "gratis_acima_de", "prazo", "faixa", "ativa"]
    list_editable = ["ativa"]
    fieldsets = [
        (None, {"fields": ["nome", "descricao", "ativa", "pede_endereco", "ordem"]}),
        ("Valor", {"fields": ["preco", "gratis_acima_de"]}),
        ("Prazo", {"fields": ["prazo", "prazo_dias"]}),
        (
            "Onde atende",
            {
                "fields": [("cep_inicio", "cep_fim")],
                "description": "Manaus vai de 69000000 a 69099999.",
            },
        ),
    ]

    @display(description="preço")
    def preco_fmt(self, obj):
        if obj.preco is None:
            return "a combinar"
        return "grátis" if obj.preco == 0 else f"R$ {obj.preco}".replace(".", ",")

    @display(description="CEPs")
    def faixa(self, obj):
        return f"{obj.cep_inicio[:5]}-{obj.cep_inicio[5:]} a {obj.cep_fim[:5]}-{obj.cep_fim[5:]}"

    def changelist_view(self, request, extra_context=None):
        if not melhor_envio.configurado():
            from django.contrib import messages

            messages.info(
                request,
                "Correios e transportadoras (Melhor Envio) ainda não estão ligados: "
                "faltam MELHOR_ENVIO_TOKEN e CEP_ORIGEM no servidor.",
            )
        return super().changelist_view(request, extra_context)
