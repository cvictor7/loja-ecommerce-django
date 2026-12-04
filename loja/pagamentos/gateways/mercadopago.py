"""Mercado Pago · Checkout Pro.

A cliente é levada para a página do Mercado Pago (Pix, cartão parcelado,
boleto, saldo). Nada de cartão passa pelo nosso servidor.

Docs: https://www.mercadopago.com.br/developers/pt/docs/checkout-pro
Credenciais de teste começam com TEST- (sandbox) e de produção com APP_USR-.
"""
import hashlib
import hmac

from django.conf import settings

from .base import Cobranca, ErroGateway, Gateway, Situacao, requisicao

API = "https://api.mercadopago.com"

STATUS = {
    "approved": "aprovado",
    "authorized": "pendente",
    "pending": "pendente",
    "in_process": "pendente",
    "in_mediation": "pendente",
    "rejected": "recusado",
    "cancelled": "cancelado",
    "refunded": "estornado",
    "charged_back": "estornado",
}

METODO = {"bank_transfer": "pix", "credit_card": "cartão", "debit_card": "débito", "ticket": "boleto", "account_money": "saldo MP"}


class MercadoPago(Gateway):
    nome = "mercadopago"

    def _cabecalhos(self, idempotencia=None):
        token = settings.MP_ACCESS_TOKEN
        if not token:
            raise ErroGateway("MP_ACCESS_TOKEN não configurado")
        cab = {"Authorization": f"Bearer {token}"}
        if idempotencia:
            cab["X-Idempotency-Key"] = idempotencia
        return cab

    def criar_cobranca(self, pedido, url_retorno, url_webhook):
        corpo = {
            "items": [
                {
                    "id": pedido.codigo,
                    "title": f"Pedido {pedido.codigo} · Loja Demo",
                    "quantity": 1,
                    "currency_id": "BRL",
                    "unit_price": float(pedido.total),
                }
            ],
            "payer": {"name": pedido.nome, **({"email": pedido.email} if pedido.email else {})},
            "external_reference": str(pedido.chave),
            "statement_descriptor": "LOJADEMO",
            "back_urls": {"success": url_retorno, "pending": url_retorno, "failure": url_retorno},
            "auto_return": "approved",
            "payment_methods": {"installments": settings.MP_MAX_PARCELAS},
        }
        if url_webhook.startswith("https://"):
            corpo["notification_url"] = url_webhook
        if pedido.reserva_ate:
            corpo["expires"] = True
            corpo["expiration_date_to"] = pedido.reserva_ate.isoformat(timespec="milliseconds")
        resposta = requisicao(
            "POST", f"{API}/checkout/preferences", self._cabecalhos(f"pref-{pedido.chave}-{pedido.total}"), corpo
        )
        url = resposta.get("sandbox_init_point") if settings.MP_SANDBOX else resposta.get("init_point")
        if not resposta.get("id") or not url:
            raise ErroGateway("Mercado Pago não devolveu o link de pagamento")
        # A preferência não é o pagamento: o id do pagamento chega depois, pelo webhook ou retorno.
        return Cobranca(id_externo="", url=url, resposta={"preferencia": resposta.get("id")}, expira_em=pedido.reserva_ate)

    def situacao(self, id_externo):
        r = requisicao("GET", f"{API}/v1/payments/{id_externo}", self._cabecalhos())
        return Situacao(
            id_externo=str(r.get("id", id_externo)),
            status=STATUS.get(r.get("status"), "pendente"),
            status_gateway=r.get("status", ""),
            referencia=r.get("external_reference", ""),
            metodo=METODO.get(r.get("payment_type_id"), r.get("payment_type_id", "")),
            resposta={k: r.get(k) for k in ("id", "status", "status_detail", "payment_type_id", "transaction_amount", "installments", "date_approved")},
        )

    def ler_webhook(self, request):
        tipo = request.GET.get("type") or request.GET.get("topic")
        id_dado = request.GET.get("data.id") or request.GET.get("id")
        if tipo not in ("payment", None) or not id_dado:
            return None
        segredo = settings.MP_WEBHOOK_SECRET
        if segredo:
            assinatura = dict(
                parte.split("=", 1) for parte in request.headers.get("x-signature", "").split(",") if "=" in parte
            )
            ts, v1 = assinatura.get("ts", "").strip(), assinatura.get("v1", "").strip()
            id_req = request.headers.get("x-request-id", "")
            manifesto = ""
            if id_dado:
                manifesto += f"id:{id_dado.lower()};"
            if id_req:
                manifesto += f"request-id:{id_req};"
            manifesto += f"ts:{ts};"
            esperado = hmac.new(segredo.encode(), manifesto.encode(), hashlib.sha256).hexdigest()
            if not ts or not hmac.compare_digest(esperado, v1):
                raise PermissionError("assinatura do Mercado Pago não confere")
        elif not settings.DEBUG and not settings.MP_SANDBOX:
            raise PermissionError("MP_WEBHOOK_SECRET é obrigatório em produção")
        return id_dado
