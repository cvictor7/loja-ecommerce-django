"""Cancela pedidos não pagos com reserva vencida e devolve as peças ao estoque.

Rodar a cada 15 minutos no servidor (agendador do Railway/Render ou cron):
    python manage.py liberar_reservas
"""
from django.core.management.base import BaseCommand

from pedidos.servicos import liberar_reservas_vencidas


class Command(BaseCommand):
    help = "Libera reservas de pedidos não pagos que passaram do prazo."

    def handle(self, *args, **opcoes):
        total = liberar_reservas_vencidas()
        self.stdout.write(self.style.SUCCESS(f"{total} pedido(s) cancelados por reserva vencida."))
