from django.urls import path

from . import views

app_name = "frete"

urlpatterns = [
    path("api/frete/", views.calcular, name="calcular"),
]
