"""Regras de pedido. Todo pedido nasce, muda de status e é cancelado por aqui.

Regra de ouro: preço, frete e embalagem são SEMPRE recalculados no servidor.
O navegador só manda o que a cliente escolheu (SKUs, quantidades, entrega).
"""
import re
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from catalogo.models import MovimentoEstoque, Variacao
from catalogo.servicos import EstoqueInsuficiente, movimentar_estoque
from frete import servicos as frete

from . import avisos
from .models import ConfiguracaoLoja, Cupom, ItemPedido, Pedido

TRANSICOES = {
    Pedido.Status.AGUARDANDO: {Pedido.Status.PAGO},
    Pedido.Status.PAGO: {Pedido.Status.ENVIADO},
    Pedido.Status.ENVIADO: {Pedido.Status.ENTREGUE},
}
CANCELAVEIS = {Pedido.Status.AGUARDANDO, Pedido.Status.PAGO}


def normalizar_whatsapp(numero):
    digitos = re.sub(r"\D", "", numero or "")
    if len(digitos) in (10, 11):
        digitos = "55" + digitos
    if not re.fullmatch(r"55\d{10,11}", digitos):
        raise ValidationError({"whatsapp": "WhatsApp com DDD, ex.: (92) 99999-9999."})
    return digitos


def cpf_valido(cpf):
    cpf = re.sub(r"\D", "", cpf or "")
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(int(cpf[i]) * (tamanho + 1 - i) for i in range(tamanho))
        digito = (soma * 10 % 11) % 10
        if digito != int(cpf[tamanho]):
            return False
    return True


def _cpf(cliente):
    from pagamentos.gateways import gateway_ativo

    gw = gateway_ativo()
    cpf = re.sub(r"\D", "", str(cliente.get("cpf") or ""))
    if gw is not None and gw.pede_cpf and not cpf:
        raise ValidationError({"cpf": "Informe o CPF (exigido para o pagamento)."})
    if cpf and not cpf_valido(cpf):
        raise ValidationError({"cpf": "CPF inválido."})
    return cpf


def avaliar_cupom(codigo, subtotal, frete=None, whatsapp=None, travar=False):
    """Confere o cupom e calcula o desconto. Levanta ValidationError com a mensagem para a cliente.

    frete=None: frete ainda não escolhido (o desconto de frete grátis é calculado depois).
    """
    codigo = "".join(str(codigo or "").split()).upper()
    if not codigo:
        return None, Decimal("0")
    qs = Cupom.objects.select_for_update() if travar else Cupom.objects
    cupom = qs.filter(codigo=codigo, ativo=True).first()
    agora = timezone.now()
    if cupom is None or (cupom.inicio and agora < cupom.inicio) or (cupom.fim and agora > cupom.fim):
        raise ValidationError({"cupom": "Cupom inválido ou fora do prazo."})
    if cupom.minimo and subtotal < cupom.minimo:
        raise ValidationError({"cupom": f"Este cupom vale para pedidos a partir de R$ {cupom.minimo:.2f}".replace(".", ",") + " em peças."})
    if cupom.limite_usos is not None and cupom.usos >= cupom.limite_usos:
        raise ValidationError({"cupom": "Este cupom já atingiu o limite de usos."})
    if cupom.um_por_cliente and whatsapp and cupom.pedidos.filter(whatsapp=whatsapp).exclude(status=Pedido.Status.CANCELADO).exists():
        raise ValidationError({"cupom": "Você já usou este cupom."})

    if cupom.tipo == Cupom.Tipo.PERCENTUAL:
        desconto = (subtotal * cupom.valor / 100).quantize(Decimal("0.01"))
    elif cupom.tipo == Cupom.Tipo.VALOR:
        desconto = min(cupom.valor, subtotal)
    else:
        desconto = frete or Decimal("0")
    return cupom, desconto


def _texto(dados, campo, maximo, obrigatorio=False):
    valor = str(dados.get(campo) or "").strip()[:maximo]
    if obrigatorio and not valor:
        raise ValidationError({campo: "Campo obrigatório."})
    return valor


MAX_PEDIDOS_ABERTOS = 3


@transaction.atomic
def criar_pedido(dados):
    """`dados` no formato do JSON da API (ver views.criar)."""
    cliente = dados.get("cliente") or {}
    endereco = dados.get("endereco") or {}
    presente = dados.get("presente") or {}

    nome = _texto(cliente, "nome", 120, obrigatorio=True)
    whatsapp = normalizar_whatsapp(cliente.get("whatsapp"))
    email = _texto(cliente, "email", 254)
    cpf = _cpf(cliente)

    # Cada pedido segura peças por 24 h. Sem este teto, alguém poderia "esvaziar" a loja
    # com pedidos que nunca paga.
    abertos = Pedido.objects.filter(whatsapp=whatsapp, status=Pedido.Status.AGUARDANDO).count()
    if abertos >= MAX_PEDIDOS_ABERTOS:
        raise ValidationError(
            {"geral": "Você já tem pedidos esperando pagamento. Pague ou fale com a loja antes de fazer outro."}
        )

    itens = frete.ler_itens(
        ",".join(f"{i.get('sku', '')}:{i.get('quantidade', 1)}" for i in dados.get("itens") or [])
    )
    cotacao = frete.cotar(endereco.get("cep"), itens)
    entrega = next((o for o in cotacao["opcoes"] if o["codigo"] == dados.get("entrega")), None)
    if entrega is None:
        raise ValidationError({"entrega": "Escolha a forma de entrega de novo."})

    campos_endereco = {"rua": "", "numero_endereco": "", "complemento": "", "bairro": "", "cidade": "", "uf": ""}
    if entrega["pede_endereco"]:
        campos_endereco = {
            "rua": _texto(endereco, "rua", 160, obrigatorio=True),
            "numero_endereco": _texto(endereco, "numero", 20, obrigatorio=True),
            "complemento": _texto(endereco, "complemento", 80),
            "bairro": _texto(endereco, "bairro", 80, obrigatorio=True),
            "cidade": _texto(endereco, "cidade", 80, obrigatorio=True),
            "uf": _texto(endereco, "uf", 2, obrigatorio=True).upper(),
        }

    config = ConfiguracaoLoja.atual()
    quer_presente = bool(presente.get("embalagem")) and config.embalagem_presente_ativa
    valor_presente = (config.embalagem_presente_preco or Decimal("0")) if quer_presente else Decimal("0")
    frete_valor = entrega["preco"] if entrega["preco"] is not None else Decimal("0")

    pedido = Pedido.objects.create(
        nome=nome,
        whatsapp=whatsapp,
        email=email,
        cpf=cpf,
        cep=cotacao["cep"],
        **campos_endereco,
        entrega_codigo=entrega["codigo"],
        entrega_nome=entrega["nome"],
        entrega_prazo=entrega.get("prazo", ""),
        entrega_a_combinar=entrega["preco"] is None,
        embalagem_presente=quer_presente,
        mensagem_presente=_texto(presente, "mensagem", 300) if quer_presente else "",
        presente_a_combinar=quer_presente and config.embalagem_presente_preco is None,
        observacao=_texto(dados, "observacao", 300),
        origem=_texto(dados.get("origem") or {}, "source", 60).lower(),
        midia=_texto(dados.get("origem") or {}, "medium", 60).lower(),
        campanha=_texto(dados.get("origem") or {}, "campaign", 100),
        subtotal=Decimal("0"),
        frete=frete_valor,
        valor_presente=valor_presente,
        total=Decimal("0"),
        reserva_ate=timezone.now() + timedelta(hours=config.reserva_horas),
    )

    variacoes = {
        v.sku: v for v in Variacao.objects.filter(sku__in=[s for s, _ in itens]).select_related("produto")
    }
    subtotal = Decimal("0")
    for sku, quantidade in itens:
        variacao = variacoes[sku]
        preco = variacao.preco_final
        ItemPedido.objects.create(
            pedido=pedido,
            variacao=variacao,
            produto_nome=variacao.produto.nome,
            variacao_nome=variacao.nome,
            sku=sku,
            preco_unitario=preco,
            quantidade=quantidade,
        )
        try:
            movimentar_estoque(
                variacao.pk, -quantidade, MovimentoEstoque.Motivo.VENDA, observacao=f"reserva {pedido.codigo}"
            )
        except EstoqueInsuficiente:
            disponivel = Variacao.objects.get(pk=variacao.pk).estoque
            raise ValidationError(
                {"itens": f"{variacao} tem só {disponivel} disponível."}
                if disponivel
                else {"itens": f"{variacao} acabou de esgotar."}
            )
        subtotal += preco * quantidade

    pedido.subtotal = subtotal
    cupom, desconto = avaliar_cupom(
        dados.get("cupom"), subtotal, frete=pedido.frete, whatsapp=whatsapp, travar=True
    )
    if cupom is not None:
        pedido.cupom, pedido.cupom_codigo, pedido.desconto = cupom, cupom.codigo, desconto
    pedido.total = subtotal + pedido.frete + pedido.valor_presente - pedido.desconto
    pedido.save(update_fields=["subtotal", "total", "cupom", "cupom_codigo", "desconto"])
    avisos.pedido_criado(pedido)
    return pedido


@transaction.atomic
def mudar_status(pedido_id, novo, codigo_rastreio=""):
    pedido = Pedido.objects.select_for_update().get(pk=pedido_id)
    if novo not in TRANSICOES.get(pedido.status, set()):
        raise ValidationError(
            f"{pedido.codigo}: não dá para ir de '{pedido.get_status_display()}' "
            f"para '{Pedido.Status(novo).label}'."
        )
    pedido.status = novo
    if novo != Pedido.Status.AGUARDANDO:
        pedido.reserva_ate = None
    if codigo_rastreio:
        pedido.codigo_rastreio = codigo_rastreio
    if novo == Pedido.Status.PAGO:
        pedido.pago_em = timezone.now()
    if novo == Pedido.Status.ENTREGUE:
        pedido.entregue_em = timezone.now()
    pedido.save(update_fields=["status", "reserva_ate", "codigo_rastreio", "pago_em", "entregue_em", "atualizado_em"])
    avisos.status_mudou(pedido)
    return pedido


@transaction.atomic
def cancelar_pedido(pedido_id, motivo="", usuario=None):
    """Cancela e devolve as peças ao estoque. Rodar duas vezes não devolve em dobro."""
    pedido = Pedido.objects.select_for_update().get(pk=pedido_id)
    if pedido.status == Pedido.Status.CANCELADO:
        return pedido
    if pedido.status not in CANCELAVEIS:
        raise ValidationError(f"{pedido.codigo} já foi {pedido.get_status_display().lower()}; use troca/devolução.")
    for item in pedido.itens.exclude(variacao=None):
        movimentar_estoque(
            item.variacao_id,
            item.quantidade,
            MovimentoEstoque.Motivo.CANCELAMENTO,
            observacao=f"{pedido.codigo} cancelado{': ' + motivo if motivo else ''}"[:200],
            usuario=usuario,
        )
    pedido.status = Pedido.Status.CANCELADO
    pedido.reserva_ate = None
    pedido.save(update_fields=["status", "reserva_ate", "atualizado_em"])
    return pedido


def liberar_reservas_vencidas(agora=None):
    """Cancela pedidos não pagos depois do prazo de reserva. Devolve quantos cancelou."""
    agora = agora or timezone.now()
    vencidos = Pedido.objects.filter(status=Pedido.Status.AGUARDANDO, reserva_ate__lt=agora)
    total = 0
    for pk in vencidos.values_list("pk", flat=True):
        cancelar_pedido(pk, motivo="reserva venceu")
        total += 1
    return total


def _reais(valor):
    texto = f"{valor:,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def mensagem_whatsapp(pedido):
    linhas = [f"Oi! Fiz o pedido *{pedido.codigo}* no site.", ""]
    for item in pedido.itens.all():
        variacao = "" if item.variacao_nome == "Único" else f" ({item.variacao_nome})"
        linhas.append(f"• {item.quantidade}× {item.produto_nome}{variacao} · {_reais(item.total)}")
    linhas.append("")
    linhas.append(f"Subtotal: {_reais(pedido.subtotal)}")
    frete_txt = "a combinar" if pedido.entrega_a_combinar else _reais(pedido.frete) if pedido.frete else "grátis"
    linhas.append(f"Entrega: {pedido.entrega_nome} · {frete_txt}")
    if pedido.embalagem_presente:
        presente_txt = "a combinar" if pedido.presente_a_combinar else _reais(pedido.valor_presente)
        linhas.append(f"Embalagem de presente: {presente_txt}")
        if pedido.mensagem_presente:
            linhas.append(f'Cartão: "{pedido.mensagem_presente}"')
    if pedido.desconto:
        linhas.append(f"Cupom {pedido.cupom_codigo}: − {_reais(pedido.desconto)}")
    linhas.append(f"*Total: {_reais(pedido.total)}*")
    if pedido.rua:
        linhas += ["", f"{pedido.rua}, {pedido.numero_endereco} {pedido.complemento}".strip(),
                   f"{pedido.bairro} · {pedido.cidade}/{pedido.uf} · CEP {pedido.cep[:5]}-{pedido.cep[5:]}"]
    linhas += ["", f"Nome: {pedido.nome}"]
    if pedido.observacao:
        linhas.append(f"Obs.: {pedido.observacao}")
    return "\n".join(linhas)


def link_whatsapp_loja(pedido):
    numero = ConfiguracaoLoja.atual().whatsapp
    return f"https://wa.me/{numero}?text={quote(mensagem_whatsapp(pedido))}"


def liberar_se_preciso(intervalo_segundos=300):
    """Libera reservas vencidas no máximo uma vez a cada 5 min.

    Chamado ao abrir a loja e o painel: assim funciona mesmo sem agendador
    (o plano grátis do Render não tem cron). Com agendador, use o comando
    liberar_reservas e isto vira só uma rede de segurança.
    """
    from django.core.cache import cache

    if cache.add("pedidos:liberar_reservas", True, intervalo_segundos):
        return liberar_reservas_vencidas()
    return 0
