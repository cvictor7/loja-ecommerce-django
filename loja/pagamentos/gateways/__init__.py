from django.conf import settings

from .asaas import Asaas
from .base import ErroGateway
from .mercadopago import MercadoPago

GATEWAYS = {"mercadopago": MercadoPago, "asaas": Asaas}


def gateway_ativo():
    """Gateway escolhido em PAGAMENTO_GATEWAY. Vazio = sem pagamento on-line (combina no WhatsApp)."""
    classe = GATEWAYS.get(settings.PAGAMENTO_GATEWAY)
    return classe() if classe else None


def gateway(nome):
    return GATEWAYS[nome]()


__all__ = ["ErroGateway", "gateway", "gateway_ativo"]
