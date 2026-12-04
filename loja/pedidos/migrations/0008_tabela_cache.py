from django.core.management import call_command
from django.db import migrations


def criar(apps, schema_editor):
    # Tabela do cache compartilhado (contadores de limite e de login). Ver config/seguranca.py.
    call_command("createcachetable", "cache_loja", database=schema_editor.connection.alias, verbosity=0)


def apagar(apps, schema_editor):
    schema_editor.execute("DROP TABLE IF EXISTS cache_loja")


class Migration(migrations.Migration):
    dependencies = [("pedidos", "0007_medicao_e_pos_venda")]
    operations = [migrations.RunPython(criar, apagar)]
