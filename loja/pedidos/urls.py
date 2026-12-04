from django.urls import path

from . import views

app_name = "pedidos"

urlpatterns = [
    path("api/pedidos/", views.criar, name="criar"),
    path("api/cupom/", views.cupom, name="cupom"),
    path("api/pedidos/<uuid:chave>/", views.acompanhar, name="acompanhar"),
]
