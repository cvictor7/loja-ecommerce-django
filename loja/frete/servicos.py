"""Cotação de frete: junta entrega própria (Manaus) + Melhor Envio.

Entrada: CEP e lista de (SKU, quantidade). Saída: opções ordenadas pelo
prazo e preço, e avisos para mostrar à cliente quando algo não deu certo.
"""
import hashlib
import json
import re
from decimal import Decimal

from django.core.cache import cache
from django.core.exceptions import ValidationError

from catalogo.models import Variacao

from . import melhor_envio
from .models import EntregaLocal

MAX_ITENS = 30
CACHE_SEGUNDOS = 60 * 30


def normalizar_cep(cep):
    digitos = re.sub(r"\D", "", cep or "")
    if len(digitos) != 8:
        raise ValidationError("Informe um CEP com 8 números.")
    return digitos


def ler_itens(texto):
    """'ANEL-NO-ARO16:2,BRINCO-ONDAS-UN:1' -> [('ANEL-NO-ARO16', 2), ...]"""
    itens = {}
    for parte in (texto or "").split(","):
        parte = parte.strip()
        if not parte:
            continue
        sku, _, qtd = parte.partition(":")
        try:
            quantidade = int(qtd or 1)
        except ValueError:
            raise ValidationError(f"Quantidade inválida em '{parte}'.")
        if quantidade < 1:
            raise ValidationError(f"Quantidade inválida em '{parte}'.")
        itens[sku.strip().upper()] = itens.get(sku.strip().upper(), 0) + quantidade
    if not itens:
        raise ValidationError("Informe ao menos um item.")
    if sum(itens.values()) > MAX_ITENS:
        raise ValidationError(f"No máximo {MAX_ITENS} peças por cotação.")
    return list(itens.items())


def _pacotes(itens):
    skus = [sku for sku, _ in itens]
    variacoes = {
        v.sku: v
        for v in Variacao.objects.filter(
            sku__in=skus, ativa=True, produto__visivel=True, produto__preco__isnull=False
        ).select_related("produto__categoria")
    }
    faltando = [sku for sku in skus if sku not in variacoes]
    if faltando:
        raise ValidationError(f"Item não encontrado: {', '.join(faltando)}.")

    pacotes, subtotal = [], Decimal("0")
    for sku, quantidade in itens:
        variacao = variacoes[sku]
        valor = variacao.preco_final or Decimal("0")
        subtotal += valor * quantidade
        pacotes.append({"id": sku, "quantidade": quantidade, "valor": valor, **variacao.produto.pacote})
    return pacotes, subtotal


def _cotar_melhor_envio(cep, pacotes):
    assinatura = json.dumps([cep, pacotes], sort_keys=True, default=str)
    chave = "frete:me:" + hashlib.sha256(assinatura.encode()).hexdigest()
    opcoes = cache.get(chave)
    if opcoes is None:
        opcoes = melhor_envio.cotar(cep, pacotes)
        cache.set(chave, opcoes, CACHE_SEGUNDOS)
    return opcoes


def cotar(cep, itens):
    cep = normalizar_cep(cep)
    pacotes, subtotal = _pacotes(itens)
    opcoes, avisos = [], []

    for entrega in EntregaLocal.objects.filter(ativa=True):
        if entrega.atende(cep):
            opcoes.append(
                {
                    "codigo": f"local-{entrega.pk}",
                    "tipo": "propria",
                    "nome": entrega.nome,
                    "descricao": entrega.descricao,
                    "preco": entrega.preco_para(subtotal),
                    "prazo_dias": entrega.prazo_dias,
                    "prazo": entrega.prazo,
                    "pede_endereco": entrega.pede_endereco,
                }
            )

    if melhor_envio.configurado():
        try:
            for opcao in _cotar_melhor_envio(cep, pacotes):
                dias = opcao["prazo_dias"]
                opcoes.append(
                    {
                        **opcao,
                        "descricao": "",
                        "pede_endereco": True,
                        "prazo": f"{dias} dia útil" if dias == 1 else f"{dias} dias úteis" if dias else "",
                    }
                )
        except melhor_envio.ErroMelhorEnvio:
            avisos.append("Não foi possível calcular Correios e transportadoras agora. Tente de novo em instantes.")
    elif not opcoes:
        avisos.append("Envio para fora de Manaus ainda não está disponível no site. Chame no WhatsApp.")

    if not opcoes and not avisos:
        avisos.append("Nenhuma opção de entrega para esse CEP. Chame no WhatsApp que a gente resolve.")

    def ordem(opcao):
        preco = opcao["preco"] if opcao["preco"] is not None else Decimal("999999")
        return (opcao["prazo_dias"] or 99, preco)

    opcoes.sort(key=ordem)
    return {"cep": cep, "subtotal": subtotal, "opcoes": opcoes, "avisos": avisos}
