from django.db import migrations, models


def retirada_sem_endereco(apps, schema_editor):
    EntregaLocal = apps.get_model("frete", "EntregaLocal")
    EntregaLocal.objects.filter(nome="Retirada combinada").update(pede_endereco=False)


class Migration(migrations.Migration):
    dependencies = [
        ("frete", "0002_entregas_iniciais"),
    ]

    operations = [
        migrations.AddField(
            model_name="entregalocal",
            name="pede_endereco",
            field=models.BooleanField(
                default=True,
                help_text="Desmarque para retirada (a cliente não informa endereço).",
                verbose_name="pede endereço",
            ),
        ),
        migrations.RunPython(retirada_sem_endereco, migrations.RunPython.noop),
    ]
