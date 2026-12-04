from django.urls import path

from . import views

app_name = "pagamentos"

urlpatterns = [
    path("pedido/<uuid:chave>", views.retorno, name="retorno"),
    path("pedido/<uuid:chave>/pagar", views.pagar, name="pagar"),
    path("api/pagamentos/webhook/<slug:nome>/", views.webhook, name="webhook"),
]
