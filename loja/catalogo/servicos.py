"""Regras de estoque. Toda mudança de quantidade passa por aqui.

`select_for_update` trava a linha da variação durante a operação: se duas
pessoas comprarem a última peça ao mesmo tempo, só uma leva.
"""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import MovimentoEstoque, Variacao


class EstoqueInsuficiente(ValidationError):
    pass


@transaction.atomic
def movimentar_estoque(variacao_id, quantidade, motivo, observacao="", usuario=None):
    if quantidade == 0:
        raise ValidationError("A quantidade não pode ser zero.")
    if motivo not in MovimentoEstoque.Motivo.values:
        raise ValidationError(f"Motivo inválido: {motivo}")
    if motivo == MovimentoEstoque.Motivo.VENDA and quantidade > 0:
        raise ValidationError("Venda tira do estoque: use quantidade negativa.")
    if motivo in (
            MovimentoEstoque.Motivo.ENTRADA,
            MovimentoEstoque.Motivo.DEVOLUCAO,
            MovimentoEstoque.Motivo.CANCELAMENTO,
        ) and quantidade < 0:
        raise ValidationError("Entrada e devolução somam ao estoque: use quantidade positiva.")

    variacao = Variacao.objects.select_for_update().get(pk=variacao_id)
    novo_saldo = variacao.estoque + quantidade
    if novo_saldo < 0:
        raise EstoqueInsuficiente(
            f"Estoque insuficiente de {variacao}: tem {variacao.estoque}, pediu {abs(quantidade)}."
        )

    variacao.estoque = novo_saldo
    variacao.save(update_fields=["estoque"])
    return MovimentoEstoque.objects.create(
        variacao=variacao,
        quantidade=quantidade,
        motivo=motivo,
        observacao=observacao,
        saldo_apos=novo_saldo,
        criado_por=usuario,
    )
