"""Settings do Horilla para rodar nativo no Windows sem escrever em upstream/.

Carrega os settings oficiais (horilla.settings) e só redireciona o que o
upstream fixa em BASE_DIR e não aceita por variável de ambiente: STATIC_ROOT,
MEDIA_ROOT e LOCALE_PATHS. Também define o SMTP de fallback (Mailpit).

Ativado por DJANGO_SETTINGS_MODULE=native_settings, com esta pasta no
PYTHONPATH. Os scripts setup.ps1 e run.ps1 fazem isso.
"""

import os
from pathlib import Path

from horilla.settings import *  # noqa: F401,F403

_runtime = Path(os.environ["HORILLA_RUNTIME_DIR"]).resolve()

# No upstream: STATIC_ROOT = BASE_DIR / "staticfiles", MEDIA_ROOT = BASE_DIR / "media/"
STATIC_ROOT = _runtime / "staticfiles"
MEDIA_ROOT = str(_runtime / "media") + os.sep

# No upstream: LOCALE_PATHS = [BASE_DIR / "horilla" / "locale"], e o compilemessages
# gravaria os .mo ao lado dos .po. Aqui os .po são copiados para runtime/locale/<app>
# pelo setup.ps1 e compilados lá. Uma entrada por pasta de locale do upstream.
_locale_root = _runtime / "locale"
LOCALE_PATHS = sorted(str(p) for p in _locale_root.iterdir() if p.is_dir()) if _locale_root.is_dir() else []

# Spike S14 (tradução pt-BR): o catálogo próprio de tools/horilla/custom/locale é
# copiado para runtime/locale/custom e vem primeiro. No Django, a primeira pasta de
# LOCALE_PATHS ganha, e só as mensagens presentes nela sobrepõem as do upstream.
_custom_locale = _locale_root / "custom"
if str(_custom_locale) in LOCALE_PATHS:
    LOCALE_PATHS.remove(str(_custom_locale))
    LOCALE_PATHS.insert(0, str(_custom_locale))

# Spike S14: estáticos de tools/horilla/custom/static sobrepõem os do upstream com o
# mesmo caminho (hoje só build/js/tourController.js). Override de template não serve:
# horilla/decorators.py reescreve TEMPLATES[0]["DIRS"] ao ser importado.
_custom_static = Path(__file__).resolve().parent.parent / "custom" / "static"
if _custom_static.is_dir():
    STATICFILES_DIRS = [_custom_static, *STATICFILES_DIRS]

# Spike S14: idioma padrão. O upstream fixa LANGUAGE_CODE = "en-us" e, de propósito,
# ignora o Accept-Language do navegador (horilla_middlewares.DefaultLanguageMiddleware):
# sem o cookie do seletor de idioma, todo mundo começa em inglês, inclusive no login.
LANGUAGE_CODE = os.environ.get("HORILLA_LANGUAGE_CODE", "pt-br")

# Spike S14: textos montados no código do upstream sem gettext, que o catálogo não alcança.
# O app próprio tools/horilla/custom/ptbr_ajustes ajusta isso na inicialização, sem
# editar upstream/ (detalhes em custom/ptbr_ajustes/apps.py).
import sys  # noqa: E402

_custom_dir = str(Path(__file__).resolve().parent.parent / "custom")
if _custom_dir not in sys.path:
    sys.path.append(_custom_dir)
# append na mesma lista, não uma lista nova: horilla_api/__init__.py acrescenta
# "geofencing" na lista de horilla.settings durante a carga dos apps.
INSTALLED_APPS.append("ptbr_ajustes.apps.PtbrAjustesConfig")

# SQLite com o web e o run_scheduler ao mesmo tempo: com o modo padrão (DEFERRED),
# uma transação que lê e depois escreve recebe "database is locked" na hora, sem
# esperar o timeout, e o run_scheduler morre (visto no primeiro boot, docs/runbook-horilla.md).
# IMMEDIATE pega o lock de escrita no início da transação, e aí o timeout vale.
if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
    DATABASES["default"].setdefault("OPTIONS", {})["transaction_mode"] = "IMMEDIATE"

# SMTP de fallback, usado enquanto não houver um servidor de e-mail cadastrado
# na tela de configurações do Horilla (DynamicEmailConfiguration).
EMAIL_HOST = os.environ.get("EMAIL_HOST", "127.0.0.1")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "1025"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = False
EMAIL_USE_SSL = False
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "horilla@example.test")
