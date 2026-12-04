"""Configurações da loja Loja Demo.

Tudo que muda entre o seu PC e o servidor vem de variáveis de ambiente
(arquivo .env em desenvolvimento). Veja .env.example.
"""
from pathlib import Path
import os
import sys

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(nome, padrao=False):
    return os.environ.get(nome, str(padrao)).strip().lower() in {"1", "true", "sim", "yes"}


def env_lista(nome, padrao=""):
    return [item.strip() for item in os.environ.get(nome, padrao).split(",") if item.strip()]


DEBUG = env_bool("DEBUG", False)

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY or SECRET_KEY == "troque-esta-chave":
    if DEBUG:
        SECRET_KEY = "dev-inseguro-apenas-local"
    else:
        raise ImproperlyConfigured("Defina SECRET_KEY no ambiente de produção.")

ALLOWED_HOSTS = env_lista("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_lista("CSRF_TRUSTED_ORIGINS", "")

# No Render, o endereço do serviço vem pronto nesta variável.
_render = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if _render:
    ALLOWED_HOSTS.append(_render)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_render}")

# Ambiente de demonstração: recria catálogo e fotos do protótipo ao subir.
DEMO = env_bool("DEMO", False)

INSTALLED_APPS = [
    # Tema do painel (precisa vir antes do django.contrib.admin)
    "unfold",
    "unfold.contrib.filters",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "catalogo",
    "frete",
    "pedidos",
    "vitrine",
    "pagamentos",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "config.seguranca.SegurancaMiddleware",
]

# Cache compartilhado entre os processos do servidor: guarda contadores de limite e de login.
# Em produção usa a tabela cache_loja do banco (criada por migração); local, memória.
if env_bool("CACHE_BANCO", not DEBUG):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache_loja"}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Limites contra robô e força bruta (ver config/seguranca.py).
# Nos testes ficam desligados (o cache em memória somaria chamadas de testes diferentes);
# os testes de segurança ligam de propósito.
LIMITES_ATIVOS = env_bool("LIMITES_ATIVOS", "test" not in sys.argv[1:2])
# Cabeçalhos com o IP real, na ordem. Render/Cloudflare: True-Client-IP. Outro servidor: ajuste.
IP_CABECALHOS = [
    "HTTP_" + c.strip().upper().replace("-", "_")
    for c in os.environ.get("IP_CABECALHO", "True-Client-IP,CF-Connecting-IP").split(",")
    if c.strip()
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Sem DATABASE_URL usa SQLite local; em produção, PostgreSQL.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Manaus"
USE_I18N = True
USE_TZ = True
# Traduções do painel que o Unfold não traz em português
LOCALE_PATHS = [BASE_DIR / "locale"]

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
# Fotos: Cloudflare R2 quando configurado; senão, pasta local (media/).
R2_BUCKET = os.environ.get("R2_BUCKET", "")
if R2_BUCKET:
    _armazenamento_fotos = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": R2_BUCKET,
            "endpoint_url": os.environ["R2_ENDPOINT"],  # https://<conta>.r2.cloudflarestorage.com
            "access_key": os.environ["R2_ACCESS_KEY_ID"],
            "secret_key": os.environ["R2_SECRET_ACCESS_KEY"],
            "custom_domain": os.environ.get("R2_DOMINIO_PUBLICO") or None,  # ex.: fotos.lojademo.com.br
            "region_name": "auto",
            "signature_version": "s3v4",
            "default_acl": None,
            "querystring_auth": False,
            "file_overwrite": False,
            "object_parameters": {"CacheControl": "public, max-age=31536000, immutable"},
        },
    }
else:
    _armazenamento_fotos = {"BACKEND": "django.core.files.storage.FileSystemStorage"}

# Backups do banco: bucket PRIVADO separado (nunca o das fotos, que é público). Sem ele, pasta local.
R2_BUCKET_BACKUP = os.environ.get("R2_BUCKET_BACKUP", "")
if R2_BUCKET_BACKUP:
    _armazenamento_backup = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": R2_BUCKET_BACKUP,
            "endpoint_url": os.environ["R2_ENDPOINT"],
            "access_key": os.environ["R2_ACCESS_KEY_ID"],
            "secret_key": os.environ["R2_SECRET_ACCESS_KEY"],
            "region_name": "auto",
            "signature_version": "s3v4",
            "default_acl": None,
            "querystring_auth": True,
            "file_overwrite": False,
        },
    }
else:
    _armazenamento_backup = {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": BASE_DIR / "backups", "base_url": None},
    }
BACKUPS_MANTER = int(os.environ.get("BACKUPS_MANTER", "30"))

# Sem R2 e com DEBUG=False, o próprio Django entrega as fotos (só para demonstração).
SERVIR_MIDIA = env_bool("SERVIR_MIDIA", False)

STORAGES = {
    "default": _armazenamento_fotos,
    "backups": _armazenamento_backup,
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# Fotos dos produtos. Em produção vão para o Cloudflare R2 (Etapa 2).
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Endereço público do site (links nos e-mails).
SITE_URL = os.environ.get("SITE_URL") or (f"https://{_render}" if _render else "http://localhost:8000")

# E-mail: Resend (API HTTP) quando houver chave; senão SMTP se configurado; senão só no console.
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Loja Demo <onboarding@resend.dev>")
if RESEND_API_KEY:
    EMAIL_BACKEND = "pedidos.email_resend.ResendBackend"
elif os.environ.get("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ["EMAIL_HOST"]
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
    EMAIL_TIMEOUT = 10
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Pagamento on-line. Vazio = sem gateway (pedido combinado no WhatsApp).
PAGAMENTO_GATEWAY = os.environ.get("PAGAMENTO_GATEWAY", "").strip().lower()  # "mercadopago" ou "asaas"
MP_ACCESS_TOKEN = os.environ.get("MP_ACCESS_TOKEN", "")
MP_WEBHOOK_SECRET = os.environ.get("MP_WEBHOOK_SECRET", "")
MP_SANDBOX = env_bool("MP_SANDBOX", True)
MP_MAX_PARCELAS = int(os.environ.get("MP_MAX_PARCELAS", "6"))
ASAAS_API_KEY = os.environ.get("ASAAS_API_KEY", "")
ASAAS_SANDBOX = env_bool("ASAAS_SANDBOX", True)
ASAAS_WEBHOOK_TOKEN = os.environ.get("ASAAS_WEBHOOK_TOKEN", "")

# False = loja escondida do Google (noindex + robots bloqueando). Ligar no lançamento.
LOJA_INDEXAVEL = env_bool("LOJA_INDEXAVEL", False)

LOGIN_URL = "/painel/login/"
LOGIN_REDIRECT_URL = "/painel/"

# Frete (Melhor Envio). Sem token e CEP de origem, só a entrega própria funciona.
MELHOR_ENVIO_TOKEN = os.environ.get("MELHOR_ENVIO_TOKEN", "")
MELHOR_ENVIO_SANDBOX = env_bool("MELHOR_ENVIO_SANDBOX", True)
MELHOR_ENVIO_EMAIL_CONTATO = os.environ.get("MELHOR_ENVIO_EMAIL_CONTATO", "contato@lojademo.com.br")
MELHOR_ENVIO_SERVICOS = os.environ.get("MELHOR_ENVIO_SERVICOS", "")  # ex.: "1,2" (PAC, SEDEX); vazio = todos
CEP_ORIGEM = "".join(ch for ch in os.environ.get("CEP_ORIGEM", "") if ch.isdigit())

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_REDIRECT_EXEMPT = [r"^saude/$"]  # verificação de saúde do servidor chega sem HTTPS
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# Painel (Unfold) com a identidade da Loja Demo: logo, Jost, creme, grafite e dourado.
def _static(caminho):
    from django.templatetags.static import static

    return lambda request: static(caminho)


def _url(nome, **kw):
    from django.urls import reverse_lazy

    return reverse_lazy(nome, kwargs=kw or None)


UNFOLD = {
    "SITE_TITLE": "Loja Demo · painel",
    "SITE_HEADER": "Loja Demo",
    "SITE_URL": "/",
    "SITE_LOGO": {"light": _static("marca/logo-loja.svg"), "dark": _static("marca/logo-loja-claro.svg")},
    "SITE_FAVICONS": [
        {"rel": "icon", "type": "image/svg+xml", "href": _static("marca/favicon.svg")},
        {"rel": "apple-touch-icon", "href": _static("marca/apple-touch-icon.png")},
    ],
    "STYLES": [_static("marca/painel.css")],
    "LOGIN": {"image": _static("marca/login.webp"), "redirect_after": lambda request: "/painel/"},
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": False,
    "BORDER_RADIUS": "8px",
    "DASHBOARD_CALLBACK": "pedidos.painel.dashboard",
    "COLORS": {
        "base": {
            "50": "#FEFCF2",
            "100": "#F7F3E6",
            "200": "#ECE6D5",
            "300": "#D9D1BC",
            "400": "#ADA48F",
            "500": "#857D6B",
            "600": "#615A4C",
            "700": "#4A4439",
            "800": "#36322A",
            "900": "#292720",
            "950": "#1B1A15",
        },
        "primary": {
            "50": "#FBF5EC",
            "100": "#F4E6D1",
            "200": "#E9CDA6",
            "300": "#DDB37F",
            "400": "#D3A36B",
            "500": "#C8945B",
            "600": "#A97A47",
            "700": "#8F6137",
            "800": "#6E4A2A",
            "900": "#50361F",
            "950": "#322213",
        },
    },
    "SIDEBAR": {
        "show_search": False,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "loja",
                "items": [
                    {"title": "Início", "icon": "home", "link": _url("admin:index")},
                    {
                        "title": "Pedidos",
                        "icon": "shopping_bag",
                        "link": _url("admin:pedidos_pedido_changelist"),
                        "badge": "pedidos.painel.badge_aguardando",
                    },
                    {"title": "Relatórios", "icon": "monitoring", "link": lambda request: "/painel/relatorios/"},
                ],
            },
            {
                "title": "catálogo",
                "items": [
                    {"title": "Peças", "icon": "diamond", "link": _url("admin:catalogo_produto_changelist")},
                    {"title": "Estoque", "icon": "inventory_2", "link": _url("admin:catalogo_movimentoestoque_changelist")},
                    {"title": "Tamanhos e SKUs", "icon": "straighten", "link": _url("admin:catalogo_variacao_changelist")},
                    {"title": "Categorias", "icon": "category", "link": _url("admin:catalogo_categoria_changelist")},
                    {"title": "Cupons", "icon": "sell", "link": _url("admin:pedidos_cupom_changelist")},
                    {"title": "Avise-me", "icon": "notifications", "link": _url("admin:catalogo_avisoestoque_changelist")},
                ],
            },
            {
                "title": "ajustes",
                "items": [
                    {"title": "Entregas", "icon": "local_shipping", "link": _url("admin:frete_entregalocal_changelist")},
                    {"title": "Configuração da loja", "icon": "storefront", "link": _url("admin:pedidos_configuracaoloja_changelist")},
                    {
                        "title": "Acessos",
                        "icon": "group",
                        "link": _url("admin:auth_user_changelist"),
                        "permission": lambda request: request.user.is_superuser,
                    },
                ],
            },
        ],
    },
}


# Registro de erros no console (aparece nos logs do Render/Railway).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simples": {"format": "%(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simples"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"django": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}

# Sentry: avisa por e-mail quando der erro no site. Só liga com SENTRY_DSN.
SENTRY_DSN = os.environ.get("SENTRY_DSN", "")
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment="demo" if DEMO else "producao",
        traces_sample_rate=0.0,
        send_default_pii=False,  # LGPD: não manda dados pessoais da cliente para o Sentry
    )
