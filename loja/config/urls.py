from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from pedidos import relatorios

admin.site.site_header = "Loja Demo"
admin.site.site_title = "Loja Demo · painel"
admin.site.index_title = "Painel da loja"

urlpatterns = [
    path("painel/relatorios/", relatorios.relatorios, name="relatorios"),
    path("painel/relatorios/pedidos.csv", relatorios.exportar_pedidos, name="relatorios_csv"),
    path("painel/", admin.site.urls),
    path("", include("catalogo.urls")),
    path("", include("frete.urls")),
    path("", include("pedidos.urls")),
    path("", include("pagamentos.urls")),
    path("", include("vitrine.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVIR_MIDIA and not settings.R2_BUCKET:
    from django.urls import re_path
    from django.views.static import serve

    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]
