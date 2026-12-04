from django.urls import path

from . import views

app_name = "catalogo"

urlpatterns = [
    path("api/produtos/", views.lista_produtos, name="produtos_json"),
    path("api/produtos/<slug:slug>/", views.detalhe_produto, name="produto_json"),
    path("saude/", views.saude, name="saude"),
]
