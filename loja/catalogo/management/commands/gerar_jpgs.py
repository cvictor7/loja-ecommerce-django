"""Gera a cópia JPG das fotos que ainda não têm (ou cujo arquivo sumiu).

    python manage.py gerar_jpgs
"""
from django.core.management.base import BaseCommand

from catalogo.imagens import gerar_jpg
from catalogo.models import ImagemProduto


class Command(BaseCommand):
    help = "Gera cópias JPG das fotos dos produtos."

    def handle(self, *args, **opcoes):
        feitas = 0
        for imagem in ImagemProduto.objects.all():
            armazenamento = imagem.arquivo_jpg.storage
            if imagem.arquivo_jpg and armazenamento.exists(imagem.arquivo_jpg.name):
                continue
            feitas += gerar_jpg(imagem)
        self.stdout.write(self.style.SUCCESS(f"{feitas} cópia(s) JPG geradas."))
