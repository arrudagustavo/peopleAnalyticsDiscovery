"""Varre as telas e APIs do Horilla em pt-BR e lista os textos que continuam em inglês.

Uso: com o Python do venv do Horilla, DJANGO_SETTINGS_MODULE=native_settings, tools/horilla/docker no
PYTHONPATH e HORILLA_DB_OVERRIDE apontando para uma CÓPIA do banco (as rotas são só GET, mas
algumas views gravam preferências):
    python varrer.py tools/horilla/upstream varredura.json

- Rotas sem parâmetro e rotas com um <int> (testadas com ids que existem: 1..3).
- Pula rotas que mudam dados num GET (excluir, aprovar, arquivar, sair...).
- Textos visíveis (sem script/style), placeholder/title/aria-label e strings de JSON.
- "Inglês" = maioria das palavras está no vocabulário dos msgid do catálogo e fora do
  vocabulário das traduções em português.
"""
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.abspath(sys.argv[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "native_settings")
import django  # noqa: E402

django.setup()
from bs4 import BeautifulSoup  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.test import Client  # noqa: E402
from django.urls import URLPattern, URLResolver, get_resolver  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from po import ler, traducao  # noqa: E402

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools", "horilla"))
en_vocab, pt_vocab = set(), set()
palavras = lambda s: re.findall(r"[A-Za-zÀ-ÿ]{2,}", s)
for f in [f"{R}/upstream/horilla/locale/pt_BR/LC_MESSAGES/django.po", f"{R}/custom/locale/pt_BR/LC_MESSAGES/django.po"]:
    for e in ler(f):
        en_vocab.update(w.lower() for w in palavras(e["msgid"]))
        pt_vocab.update(w.lower() for w in palavras(traducao(e)))
so_en = en_vocab - pt_vocab
# Palavras inglesas que aparecem também em traduções (termos mantidos) não contam.
IGNORAR = re.compile(r"^(https?://|[\d\W_]+$|[A-Z]{1,4}\d*$|[a-z]+(_[a-z]+)+$)")


def ingles(texto):
    t = texto.strip()
    if len(t) < 2 or IGNORAR.match(t) or len(t) > 300:
        return False
    ws = [w.lower() for w in palavras(t)]
    if not ws:
        return False
    en = sum(w in so_en for w in ws)
    return en >= 1 and en / len(ws) >= 0.5


PERIGO = re.compile(r"delete|remove|archive|approve|reject|logout|cancel|bulk|export|download|toggle|clear|reset|send|mail|"
                    r"import|revoke|unarchive|duplicate|restore|confirm|paid|finali|mark|lock|unlock|switch|update-|-update|"
                    r"create-|-create|add-|assign|shift-change|run|trigger|generate|sync|backup|test-email|initiali|sign|"
                    r"deactivate|activate|accept|decline|close|reopen|move|change-|-change|convert|validate|complete|redirect", re.I)


def rotas(res, prefixo=""):
    for p in res.url_patterns:
        r = prefixo + str(p.pattern)
        if isinstance(p, URLResolver):
            yield from rotas(p, r)
        elif isinstance(p, URLPattern):
            yield r


alvos = set()
for r in rotas(get_resolver()):
    r = r.lstrip("^").replace("$", "")
    if PERIGO.search(r) or "api/" in r and "dashboard" not in r:
        continue
    params = re.findall(r"<[^>]+>", r)
    if not params:
        alvos.add("/" + r)
    elif len(params) == 1 and re.match(r"<(int:)?[a-z_]*(id|pk)[a-z_]*>", params[0]):
        for i in (1, 2, 3):
            alvos.add("/" + r.replace(params[0], str(i)))
alvos = sorted(a for a in alvos if "(?P" not in a and "\\" not in a and not a.startswith("/admin/"))

admin = get_user_model().objects.filter(is_superuser=True).order_by("id").first()
c = Client(SERVER_NAME="127.0.0.1", SERVER_PORT="8001", raise_request_exception=False)
c.force_login(admin)

achados = defaultdict(set)
status = defaultdict(int)


def coleta_json(obj, pagina):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and k in ("label", "title", "name", "message", "text", "status_display", "type", "tooltip", "heading", "description") and ingles(v):
                achados[v.strip()].add(pagina)
            else:
                coleta_json(v, pagina)
    elif isinstance(obj, list):
        for v in obj:
            coleta_json(v, pagina)


print(len(alvos), "rotas", flush=True)
for n, url in enumerate(alvos, 1):
    if n % 200 == 0:
        print(n, flush=True)
    try:
        r = c.get(url)
        if r.status_code != 200:
            r = c.get(url, HTTP_HX_REQUEST="true")
    except Exception:
        status["exceção"] += 1
        continue
    status[r.status_code] += 1
    if r.status_code != 200:
        continue
    ctype = r.headers.get("Content-Type", "")
    if "json" in ctype:
        try:
            coleta_json(json.loads(r.content), url)
        except ValueError:
            pass
        continue
    if "html" not in ctype:
        continue
    soup = BeautifulSoup(r.content, "html.parser")
    for t in soup(["script", "style", "noscript", "template"]):
        t.decompose()
    for s in soup.stripped_strings:
        if ingles(s):
            achados[s].add(url)
    for el in soup.find_all(attrs={"placeholder": True}):
        if ingles(el["placeholder"]):
            achados["[placeholder] " + el["placeholder"].strip()].add(url)
    for attr in ("title", "aria-label", "data-tooltip"):
        for el in soup.find_all(attrs={attr: True}):
            v = el.get(attr)
            if isinstance(v, str) and ingles(v):
                achados[f"[{attr}] " + v.strip()].add(url)

saida = sorted(({"texto": k, "paginas": len(v), "exemplo": sorted(v)[:3], "todas": sorted(v)} for k, v in achados.items()),
               key=lambda x: -x["paginas"])
json.dump({"rotas": len(alvos), "status": dict(status), "achados": saida},
          open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("status:", dict(status), "| textos em inglês distintos:", len(saida))
