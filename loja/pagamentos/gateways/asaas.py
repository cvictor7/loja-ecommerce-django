"""Asaas · fatura com Pix, cartão e boleto.

A cliente recebe o link da fatura do Asaas e escolhe a forma de pagar.
O Asaas exige CPF do cliente, por isso o checkout pede CPF com este gateway.

Docs: https://docs.asaas.com · chave no header access_token (não é Bearer).
Sandbox: https://api-sandbox.asaas.com/v3 (chave $aact_hmlg_...)
Produção: https://api.asaas.com/v3 (chave $aact_prod_...)
"""
import hmac
import json
import logging

from django.conf import settings

from .base import Cobranca, ErroGateway, Gateway, Situacao, requisicao

log = logging.getLogger(__name__)

STATUS = {
    "PENDING": "pendente",
    "AWAITING_RISK_ANALYSIS": "pendente",
    "RECEIVED": "aprovado",
    "CONFIRMED": "aprovado",
    "RECEIVED_IN_CASH": "aprovado",
    "OVERDUE": "expirado",
    "REFUNDED": "estornado",
    "REFUND_REQUESTED": "estornado",
    "REFUND_IN_PROGRESS": "estornado",
    "CHARGEBACK_REQUESTED": "estornado",
    "CHARGEBACK_DISPUTE": "estornado",
    "AWAITING_CHARGEBACK_REVERSAL": "estornado",
    "DUNNING_REQUESTED": "expirado",
    "DUNNING_RECEIVED": "aprovado",
}
METODO = {"PIX": "pix", "CREDIT_CARD": "cartão", "BOLETO": "boleto", "DEBIT_CARD": "débito"}
EVENTOS_IGNORADOS = {"PAYMENT_CREATED", "PAYMENT_UPDATED", "PAYMENT_CHECKOUT_VIEWED", "PAYMENT_BANK_SLIP_VIEWED"}


class Asaas(Gateway):
    nome = "asaas"
    pede_cpf = True

    def _base(self):
        return "https://api-sandbox.asaas.com/v3" if settings.ASAAS_SANDBOX else "https://api.asaas.com/v3"

    def _cab(self):
        if not settings.ASAAS_API_KEY:
            raise ErroGateway("ASAAS_API_KEY não configurada")
        return {"access_token": settings.ASAAS_API_KEY}

    def criar_cobranca(self, pedido, url_retorno, url_webhook):
        if not pedido.cpf:
            raise ErroGateway("CPF é obrigatório para cobrar pelo Asaas")
        cliente = requisicao(
            "POST",
            f"{self._base()}/customers",
            self._cab(),
            {
                "name": pedido.nome,
                "cpfCnpj": pedido.cpf,
                "mobilePhone": pedido.whatsapp[2:],
                **({"email": pedido.email} if pedido.email else {}),
                "externalReference": str(pedido.chave),
                "notificationDisabled": True,
            },
        )
        vencimento = (pedido.reserva_ate or pedido.criado_em).date().isoformat()
        corpo = {
            "customer": cliente["id"],
            "billingType": "UNDEFINED",  # a cliente escolhe Pix, cartão ou boleto na fatura
            "value": float(pedido.total),
            "dueDate": vencimento,
            "description": f"Pedido {pedido.codigo} · Loja Demo",
            "externalReference": str(pedido.chave),
        }
        cobranca = None
        if url_retorno.startswith("https://"):
            # O Asaas só aceita voltar para um domínio cadastrado em Minha Conta > Informações (site).
            # Se não estiver cadastrado, ele recusa a cobrança: aí criamos sem o retorno automático.
            try:
                cobranca = requisicao(
                    "POST", f"{self._base()}/payments", self._cab(),
                    {**corpo, "callback": {"successUrl": url_retorno, "autoRedirect": True}},
                )
            except ErroGateway:
                log.warning("Asaas recusou o retorno automático; criando cobrança sem ele.")
        if cobranca is None:
            cobranca = requisicao("POST", f"{self._base()}/payments", self._cab(), corpo)
        if not cobranca.get("id") or not cobranca.get("invoiceUrl"):
            raise ErroGateway("Asaas não devolveu a fatura")
        return Cobranca(cobranca["id"], cobranca["invoiceUrl"], {"id": cobranca["id"], "status": cobranca.get("status")}, pedido.reserva_ate)

    def situacao(self, id_externo):
        r = requisicao("GET", f"{self._base()}/payments/{id_externo}", self._cab())
        return Situacao(
            id_externo=r.get("id", id_externo),
            status=STATUS.get(r.get("status"), "pendente"),
            status_gateway=r.get("status", ""),
            referencia=r.get("externalReference", ""),
            metodo=METODO.get(r.get("billingType"), ""),
            resposta={k: r.get(k) for k in ("id", "status", "billingType", "value", "netValue", "paymentDate", "installmentCount")},
        )

    def ler_webhook(self, request):
        token = settings.ASAAS_WEBHOOK_TOKEN
        if not token:
            raise PermissionError("ASAAS_WEBHOOK_TOKEN não configurado")
        recebido = request.headers.get("asaas-access-token", "")
        if not hmac.compare_digest(recebido, token):
            raise PermissionError("token do Asaas não confere")
        try:
            corpo = json.loads(request.body or b"{}")
        except ValueError:
            return None
        if corpo.get("event") in EVENTOS_IGNORADOS:
            return None
        return (corpo.get("payment") or {}).get("id")
