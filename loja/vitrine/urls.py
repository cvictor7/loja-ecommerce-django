from django.urls import path, re_path

from . import views

app_name = "vitrine"

urlpatterns = [
    path("", views.loja, name="loja"),
    re_path(r"^c/(?P<slug>[\w-]+)/?$", views.loja, {"tipo": "c"}, name="categoria"),
    re_path(r"^p/(?P<slug>[\w-]+)/?$", views.loja, {"tipo": "p"}, name="produto"),
    re_path(r"^sacola/?$", views.loja, {"tipo": "sacola"}, name="sacola"),
    path("trocas", views.politica, {"pagina": "trocas"}, name="trocas"),
    path("privacidade", views.politica, {"pagina": "privacidade"}, name="privacidade"),
    path("favicon.ico", views.favicon),
    path("robots.txt", views.robots),
    path("sitemap.xml", views.sitemap),
    path("catalogo/meta.csv", views.catalogo_meta, name="catalogo_meta"),
    path("api/avise-me/", views.avise_me, name="avise_me"),
]
