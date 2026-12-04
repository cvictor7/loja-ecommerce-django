"""Backup do banco em JSON compactado.

    python manage.py backup_banco          # cria um backup e apaga os mais antigos (mantém BACKUPS_MANTER)
    python manage.py loaddata ARQUIVO      # restaura (num banco vazio, depois do migrate)

Vai para o bucket privado R2_BUCKET_BACKUP quando configurado; senão, para a pasta backups/.
Rodar 1x por dia (agendador do Railway). Fotos ficam no R2 e não entram aqui.
"""
import gzip
import io
import secrets

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

FORA = ["contenttypes", "auth.permission", "sessions", "admin.logentry"]


class Command(BaseCommand):
    help = "Faz backup do banco (JSON .gz) e mantém só os mais recentes."

    def handle(self, *args, **opcoes):
        destino = storages["backups"]
        dados = io.StringIO()
        call_command("dumpdata", exclude=FORA, natural_foreign=True, natural_primary=True, indent=None, stdout=dados)
        conteudo = gzip.compress(dados.getvalue().encode("utf-8"))
        # Sufixo aleatório: o nome não é adivinhável mesmo que o bucket fosse exposto por engano.
        nome = f"lojademo-{timezone.localtime():%Y%m%d-%H%M}-{secrets.token_hex(4)}.json.gz"
        salvo = destino.save(nome, ContentFile(conteudo))

        existentes = sorted(n for n in destino.listdir("")[1] if n.startswith("lojademo-") and n.endswith(".json.gz"))
        apagados = 0
        for antigo in existentes[: max(0, len(existentes) - settings.BACKUPS_MANTER)]:
            destino.delete(antigo)
            apagados += 1
        self.stdout.write(self.style.SUCCESS(f"Backup {salvo} ({len(conteudo) // 1024} KB). Antigos apagados: {apagados}."))
