"""Cria duas entregas próprias de exemplo, DESLIGADAS.

A dona confirma valor e prazo no painel e liga.
"""
from django.db import migrations


def criar(apps, schema_editor):
    EntregaLocal = apps.get_model("frete", "EntregaLocal")
    if EntregaLocal.objects.exists():
        return
    EntregaLocal.objects.create(
        nome="Motoboy em Manaus",
        descricao="Entrega no seu endereço. Valor e horário a confirmar.",
        preco=None,
        prazo="1 dia útil",
        prazo_dias=1,
        ativa=False,
        ordem=1,
    )
    EntregaLocal.objects.create(
        nome="Retirada combinada",
        descricao="Combine local e horário pelo WhatsApp.",
        preco=0,
        prazo="a combinar",
        prazo_dias=1,
        ativa=False,
        ordem=2,
    )


class Migration(migrations.Migration):
    dependencies = [("frete", "0001_initial")]
    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]
