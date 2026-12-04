"""Proteções que não dependem de serviço externo.

- ip_cliente: IP real de quem acessa, sem confiar em cabeçalho que o visitante pode inventar.
- limite: decorador que segura excesso de chamadas por IP (robô, spam, força bruta).
- Bloqueio do login do painel depois de várias senhas erradas.
- Cabeçalhos extras de segurança em todas as respostas.
"""
import functools
import hashlib
import logging

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.dispatch import receiver
from django.http import HttpResponse, JsonResponse

log = logging.getLogger("seguranca")


def ip_cliente(request):
    """No Render há a Cloudflare na frente: ela grava o IP real em True-Client-IP e o visitante
    não consegue forjar. O X-Forwarded-For só recebe acréscimos, então qualquer um escreve nele.
    Em outro servidor, aponte IP_CABECALHO para o cabeçalho confiável de lá."""
    for chave in settings.IP_CABECALHOS:
        valor = request.META.get(chave, "").strip()
        if valor:
            return valor.split(",")[0].strip()[:64]
    return request.META.get("REMOTE_ADDR", "")[:64]


def _chave(nome, ident):
    return "lim:" + nome + ":" + hashlib.sha256(ident.encode()).hexdigest()[:24]


def excedeu(nome, ident, maximo, janela):
    """Soma 1 ao contador e diz se passou do máximo na janela (segundos)."""
    chave = _chave(nome, ident)
    if cache.add(chave, 1, janela):
        return False
    try:
        total = cache.incr(chave)
    except ValueError:  # expirou entre o add e o incr
        cache.add(chave, 1, janela)
        return False
    return total > maximo


def limite(nome, maximo, janela):
    """@limite("pedido", 5, 3600) → até 5 chamadas por IP por hora; depois responde 429."""

    def decorador(view):
        @functools.wraps(view)
        def envolvida(request, *args, **kwargs):
            if settings.LIMITES_ATIVOS and excedeu(nome, ip_cliente(request), maximo, janela):
                log.warning("Limite '%s' atingido por %s", nome, ip_cliente(request))
                texto = "Muitas tentativas em pouco tempo. Espere alguns minutos e tente de novo."
                if request.path.startswith("/api/"):
                    resposta = JsonResponse({"erro": texto, "erros": {"geral": [texto]}}, status=429)
                else:
                    resposta = HttpResponse(texto, status=429, content_type="text/plain; charset=utf-8")
                resposta["Retry-After"] = str(janela)
                return resposta
            return view(request, *args, **kwargs)

        return envolvida

    return decorador


# ---------------------------------------------------------------- login do painel

LOGIN_MAX_ERROS = 5
LOGIN_BLOQUEIO = 15 * 60


def _chave_login(ip):
    return _chave("login", ip)


def login_bloqueado(request):
    return cache.get(_chave_login(ip_cliente(request)), 0) >= LOGIN_MAX_ERROS


@receiver(user_login_failed)
def _senha_errada(sender, credentials=None, request=None, **kwargs):
    if request is None:
        return
    ip = ip_cliente(request)
    chave = _chave_login(ip)
    if not cache.add(chave, 1, LOGIN_BLOQUEIO):
        try:
            erros = cache.incr(chave)
        except ValueError:
            cache.add(chave, 1, LOGIN_BLOQUEIO)
            erros = 1
        if erros == LOGIN_MAX_ERROS:
            usuario = (credentials or {}).get("username", "")
            log.warning("Login do painel bloqueado por 15 min: IP %s, usuário tentado %r", ip, usuario[:40])


@receiver(user_logged_in)
def _entrou(sender, request=None, **kwargs):
    if request is not None:
        cache.delete(_chave_login(ip_cliente(request)))


class SegurancaMiddleware:
    """Bloqueia o login do painel após erros seguidos e põe cabeçalhos extras."""

    PAGINA_BLOQUEIO = (
        "<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>Aguarde</title><body style='font-family:sans-serif;max-width:420px;margin:15vh auto;padding:0 20px'>"
        "<h1 style='font-weight:400'>Muitas senhas erradas</h1>"
        "<p>Por segurança, o acesso ao painel ficou pausado por 15 minutos. Depois disso, tente de novo.</p>"
        "<p><a href='/painel/login/'>Voltar ao login</a></p></body>"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            settings.LIMITES_ATIVOS
            and request.method == "POST"
            and request.path.rstrip("/") == "/painel/login"
            and login_bloqueado(request)
        ):
            resposta = HttpResponse(self.PAGINA_BLOQUEIO, status=429)
            resposta["Retry-After"] = str(LOGIN_BLOQUEIO)
            return resposta

        resposta = self.get_response(request)
        resposta.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        # Ninguém pode colocar a loja dentro de outro site (complementa o X-Frame-Options).
        resposta.setdefault("Content-Security-Policy", "frame-ancestors 'self'; base-uri 'self'; object-src 'none'")
        if request.path.startswith("/painel/"):
            resposta["Cache-Control"] = "no-store"
            resposta.setdefault("X-Robots-Tag", "noindex, nofollow")
        return resposta
