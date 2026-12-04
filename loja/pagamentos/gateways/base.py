"""O que todo gateway precisa saber fazer. Trocar de gateway = trocar esta peça."""
import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger(__name__)


class ErroGateway(Exception):
    pass


class Cobranca:
    """Resposta de uma cobrança criada no gateway."""

    def __init__(self, id_externo, url, resposta=None, expira_em=None):
        self.id_externo = id_externo
        self.url = url
        self.resposta = resposta or {}
        self.expira_em = expira_em


class Situacao:
    """Status de uma cobrança lido do gateway, já traduzido para o nosso."""

    def __init__(self, id_externo, status, status_gateway, referencia, metodo="", resposta=None):
        self.id_externo = id_externo
        self.status = status
        self.status_gateway = status_gateway
        self.referencia = referencia  # chave do pedido que mandamos ao criar
        self.metodo = metodo
        self.resposta = resposta or {}


class Gateway:
    nome = ""
    pede_cpf = False

    def criar_cobranca(self, pedido, url_retorno, url_webhook):
        raise NotImplementedError

    def situacao(self, id_externo):
        raise NotImplementedError

    def ler_webhook(self, request):
        """Valida a notificação e devolve o id da cobrança (ou None para ignorar).

        Levanta PermissionError se a assinatura/token não confere."""
        raise NotImplementedError


def requisicao(metodo, url, cabecalhos, corpo=None, timeout=12):
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    req = urllib.request.Request(url, data=dados, method=metodo, headers={
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "LojaDemo/1.0",
        **cabecalhos,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resposta:
            return json.loads(resposta.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as erro:
        try:
            detalhe = erro.read().decode("utf-8")[:500]
        except Exception:  # noqa: BLE001
            detalhe = ""
        log.warning("Gateway respondeu %s em %s: %s", erro.code, url, detalhe)
        raise ErroGateway(f"Gateway respondeu {erro.code}") from erro
    except (urllib.error.URLError, TimeoutError, ValueError) as erro:
        log.warning("Falha ao falar com o gateway (%s): %s", url, erro)
        raise ErroGateway("Gateway indisponível") from erro
