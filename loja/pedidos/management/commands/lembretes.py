"""Pós-venda automático: lembrete de pagamento, e-mail de pós-venda e avise-me.

Rodar a cada 15 min no servidor:
    python manage.py lembretes
"""
from django.core.management.base import BaseCommand

from pedidos.posvenda import rodar


class Command(BaseCommand):
    help = "Envia lembretes de pagamento, e-mails de pós-venda e avisos de volta ao estoque."

    def handle(self, *args, **opcoes):
        r = rodar()
        self.stdout.write(self.style.SUCCESS(
            f"Lembretes de pagamento: {r['pagamento']} · pós-venda: {r['pos_venda']} · avise-me: {r['avise_me']}"
        ))
