"""Início do painel e contadores da barra lateral."""
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from catalogo.models import Produto, Variacao

from pagamentos.models import Pagamento

from .models import Pedido

ESTOQUE_BAIXO = 1


def badge_aguardando(request):
    n = Pedido.objects.filter(status=Pedido.Status.AGUARDANDO).count()
    return n or None


def _saudacao():
    hora = timezone.localtime().hour
    return "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"


def dashboard(request, context):
    from .servicos import liberar_se_preciso

    liberar_se_preciso()
    from . import posvenda

    posvenda.rodar_se_preciso()
    agora = timezone.localtime()
    inicio_mes = agora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    validos = Pedido.objects.exclude(status__in=[Pedido.Status.CANCELADO, Pedido.Status.AGUARDANDO])
    mes = validos.filter(criado_em__gte=inicio_mes).aggregate(total=Sum("total"), n=Count("id"))

    pendencias = Produto.objects.filter(
        Q(preco__isnull=True) | Q(nome_provisorio=True) | Q(foto_baixa_qualidade=True)
    ).count()

    context.update(
        {
            "rh_saudacao": _saudacao(),
            "rh_nome": request.user.first_name or request.user.get_username(),
            "rh_aguardando": Pedido.objects.filter(status=Pedido.Status.AGUARDANDO).count(),
            "rh_para_enviar": Pedido.objects.filter(status=Pedido.Status.PAGO).count(),
            "rh_vendas_mes": mes["total"] or 0,
            "rh_pedidos_mes": mes["n"] or 0,
            "rh_mes_nome": [
                "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                "agosto", "setembro", "outubro", "novembro", "dezembro",
            ][agora.month - 1],
            "rh_visiveis": Produto.objects.filter(visivel=True).count(),
            "rh_pendencias": pendencias,
            "rh_ultimos": Pedido.objects.order_by("-criado_em")[:6],
            "rh_estoque_baixo": Variacao.objects.filter(
                ativa=True, produto__visivel=True, estoque__lte=ESTOQUE_BAIXO
            ).select_related("produto").order_by("estoque", "produto__nome")[:8],
            "rh_problemas": Pagamento.objects.exclude(problema="").select_related("pedido")[:5],
            "rh_vencendo": Pedido.objects.filter(
                status=Pedido.Status.AGUARDANDO, reserva_ate__lte=agora + timedelta(hours=3)
            ).count(),
        }
    )
    return context
