"""Deixa o ambiente de demonstração pronto. Roda toda vez que o servidor sobe.

- banco vazio: importa os 37 itens do protótipo, com estoque de teste;
- fotos sumiram (o servidor grátis apaga arquivos ao hibernar): copia de novo
  as do protótipo, com o mesmo nome;
- cria o usuário do painel a partir de DJANGO_SUPERUSER_USERNAME/PASSWORD;
- liga as entregas de exemplo com valores de teste.

Só faz alguma coisa com DEMO=True. Pode rodar quantas vezes quiser.
"""
import os
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management import call_command
from django.core.management.base import BaseCommand

from catalogo.models import ImagemProduto, Produto
from frete.models import EntregaLocal

FOTOS_PROTOTIPO = settings.BASE_DIR.parent / "prototipo" / "assets" / "img"


class Command(BaseCommand):
    help = "Prepara o ambiente de demonstração (só com DEMO=True)."

    def handle(self, *args, **opcoes):
        if not settings.DEMO:
            self.stdout.write("DEMO desligado: nada a fazer.")
            return

        if not Produto.objects.exists():
            call_command("importar_prototipo", "--estoque-demo", "3", "--visiveis", stdout=self.stdout)
            EntregaLocal.objects.filter(nome__startswith="Motoboy").update(ativa=True, preco=15)
            EntregaLocal.objects.filter(nome__startswith="Retirada").update(ativa=True)

        # Roupas ainda sem preço aparecem como "sob consulta" na demonstração.
        Produto.objects.filter(categoria__slug="roupas", preco__isnull=True, visivel=False).update(visivel=True)
        restauradas = self._restaurar_fotos()
        call_command("gerar_jpgs", stdout=self.stdout)
        usuario = self._usuario()
        self.stdout.write(
            self.style.SUCCESS(f"Demo pronta. Fotos restauradas: {restauradas}. Usuário do painel: {usuario or '—'}.")
        )

    def _restaurar_fotos(self):
        armazenamento = ImagemProduto._meta.get_field("arquivo").storage
        total = 0
        for imagem in ImagemProduto.objects.all():
            if not imagem.arquivo or armazenamento.exists(imagem.arquivo.name):
                continue
            original = FOTOS_PROTOTIPO / Path(imagem.arquivo.name).name
            if not original.exists():
                continue
            with original.open("rb") as arquivo:
                salvo = armazenamento.save(imagem.arquivo.name, File(arquivo))
            if salvo != imagem.arquivo.name:
                imagem.arquivo.name = salvo
                imagem.save(update_fields=["arquivo"])
            total += 1
        return total

    def _usuario(self):
        nome = os.environ.get("DJANGO_SUPERUSER_USERNAME")
        senha = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        if not nome or not senha:
            return None
        Usuario = get_user_model()
        if not Usuario.objects.filter(username=nome).exists():
            usuario = Usuario.objects.create_superuser(nome, os.environ.get("DJANGO_SUPERUSER_EMAIL", ""), senha)
            usuario.first_name = nome.capitalize()
            usuario.save(update_fields=["first_name"])
        return nome
