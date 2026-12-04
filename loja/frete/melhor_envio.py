"""Cliente mínimo da API do Melhor Envio (só cotação).

Documentação: https://docs.melhorenvio.com.br/reference/calculo-de-fretes-por-produtos
Endpoint: POST /api/v2/me/shipment/calculate

Sem biblioteca externa: usa urllib da própria linguagem.
"""
import json
import logging
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation

from django.conf import settings

log = logging.getLogger(__name__)

URL_PRODUCAO = "https://melhorenvio.com.br"
URL_SANDBOX = "https://sandbox.melhorenvio.com.br"


class ErroMelhorEnvio(Exception):
    pass


def configurado():
    return bool(settings.MELHOR_ENVIO_TOKEN and settings.CEP_ORIGEM)


def _url_base():
    return URL_SANDBOX if settings.MELHOR_ENVIO_SANDBOX else URL_PRODUCAO


def _decimal(valor):
    try:
        return Decimal(str(valor)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError):
        return None


def cotar(cep_destino, pacotes, timeout=8):
    """Cota o frete. `pacotes` é uma lista de dicts com id, quantidade, valor e medidas.

    Devolve uma lista de opções já limpas (sem as que a transportadora recusou).
    """
    corpo = {
        "from": {"postal_code": settings.CEP_ORIGEM},
        "to": {"postal_code": cep_destino},
        "products": [
            {
                "id": p["id"],
                "width": p["largura_cm"],
                "height": p["altura_cm"],
                "length": p["comprimento_cm"],
                "weight": round(p["peso_g"] / 1000, 3),
                "insurance_value": float(p["valor"]),
                "quantity": p["quantidade"],
            }
            for p in pacotes
        ],
        "options": {"receipt": False, "own_hand": False},
    }
    if settings.MELHOR_ENVIO_SERVICOS:
        corpo["services"] = settings.MELHOR_ENVIO_SERVICOS

    requisicao = urllib.request.Request(
        f"{_url_base()}/api/v2/me/shipment/calculate",
        data=json.dumps(corpo).encode("utf-8"),
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.MELHOR_ENVIO_TOKEN}",
            # O Melhor Envio pede nome da aplicação e e-mail de contato aqui.
            "User-Agent": f"LojaDemo ({settings.MELHOR_ENVIO_EMAIL_CONTATO})",
        },
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
            dados = json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        log.warning("Melhor Envio respondeu %s", erro.code)
        raise ErroMelhorEnvio(f"Melhor Envio respondeu {erro.code}") from erro
    except (urllib.error.URLError, TimeoutError, ValueError) as erro:
        log.warning("Falha ao falar com o Melhor Envio: %s", erro)
        raise ErroMelhorEnvio("Melhor Envio indisponível") from erro

    if isinstance(dados, dict):  # um único serviço volta como objeto
        dados = [dados]

    opcoes = []
    for servico in dados:
        if not isinstance(servico, dict) or servico.get("error"):
            continue
        preco = _decimal(servico.get("custom_price") or servico.get("price"))
        if preco is None:
            continue
        prazo = servico.get("custom_delivery_time") or servico.get("delivery_time")
        empresa = (servico.get("company") or {}).get("name", "")
        opcoes.append(
            {
                "codigo": f"me-{servico.get('id')}",
                "tipo": "transportadora",
                "nome": f"{empresa} {servico.get('name', '')}".strip(),
                "preco": preco,
                "prazo_dias": int(prazo) if prazo else None,
            }
        )
    return opcoes
