"""Auditoria do pt-BR no Horilla: renderiza páginas como admin em pt-br e
classifica os textos visíveis contra o catálogo pt_BR. Uso:
python ptbr_audit.py <locale_root> <saida.json>
(rodar com DJANGO_SETTINGS_MODULE=native_settings e o cwd fora do upstream)
"""
import json, re, sys, glob, os
import django
django.setup()
from django.test import Client
from django.contrib.auth import get_user_model
from bs4 import BeautifulSoup

locale_root, out_path = sys.argv[1], sys.argv[2]

def parse_po(path):
    """msgid -> msgstr; entradas fuzzy contam como sem tradução (o msgfmt as ignora)."""
    entries, cur, field, fuzzy = {}, None, None, False

    def flush():
        if cur and cur["id"]:
            entries[cur["id"]] = "" if cur["fuzzy"] else cur["str"]

    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("#,") and "fuzzy" in line:
            fuzzy = True
            continue
        if line.startswith("#"):
            continue
        m = re.match(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[(\d+)\])?) "(.*)"$', line)
        if m:
            key, idx, val = m.groups()
            if key == "msgctxt" or (key == "msgid" and field != "ctxt"):
                flush()
                cur = {"id": "", "str": "", "fuzzy": fuzzy}
                fuzzy = False
            if key == "msgctxt":
                field = "ctxt"
            elif key == "msgid":
                field = "id"
            elif key == "msgid_plural":
                field = "plural"
            else:
                field = "str" if idx in (None, "0") else "skip"
            if field in ("id", "str"):
                cur[field] += val
        elif line.startswith('"') and cur is not None and field in ("id", "str"):
            cur[field] += line[1:-1]
    flush()
    return entries

catalog = {}
for po in glob.glob(os.path.join(locale_root, "*", "pt_BR", "LC_MESSAGES", "*.po")):
    for k, v in parse_po(po).items():
        if v or k not in catalog:
            catalog[k] = v
norm = lambda s: re.sub(r"\s+", " ", s.replace("\\n", " ").replace('\\"', '"')).strip()
cat_norm = {norm(k): norm(v) for k, v in catalog.items()}
translated_values = {v for v in cat_norm.values() if v}

EN = re.compile(r"\b(the|of|to|and|your|you|for|with|is|are|this|that|all|add|create|view|new|no|not|found|select|search|filter|today|by|in|on|from|save|cancel|delete|edit|request|requests|employee|employees|leave|total|status|date|name|type|details|show|hide|more|actions|action|export|import|setup|finish|get|started|welcome|checked|work|shift|schedule|day|days|month|year|week|hours|records|record|settings|candidate|candidates|stage|stages|job|position|department|company|manager|approve|approved|reject|rejected|pending|yes|ok|upload|download|apply|clear|reset|next|previous|back|close|open)\b", re.I)
PT = re.compile(r"[ãõçáéíóúâêô]|\b(de|do|da|dos|das|para|com|não|sim|um|uma|os|as|em|por|seu|sua|todos|todas|novo|nova|adicionar|criar|ver|salvar|cancelar|excluir)\b", re.I)

PAGES = [
    "/dashboard/", "/employee/employee-view/", "/employee/employee-view-new/",
    "/employee/organisation-chart/", "/attendance/dashboard/", "/leave/dashboard/",
    "/leave/request-view/", "/payroll/dashboard/", "/payroll/view-contract/",
    "/recruitment/dashboard/", "/recruitment/recruitment-view/", "/recruitment/candidate-view/",
    "/onboarding/dashboard/", "/onboarding/onboarding-view/", "/offboarding/dashboard/",
    "/offboarding/offboarding-pipeline/", "/pms/dashboard/", "/pms/objective-list-view/",
    "/report/standard/", "/configuration/holiday-view/", "/settings/mail-server-conf/",
    "/settings/system-preferences-view/",
]

User = get_user_model()
admin = User.objects.filter(is_superuser=True).order_by("id").first()
c = Client(SERVER_NAME="127.0.0.1", SERVER_PORT="8001")
c.force_login(admin)
c.cookies["django_language"] = "pt-br"

report = {}
for path in PAGES:
    r = c.get(path, follow=True)
    soup = BeautifulSoup(r.content, "html.parser")
    for t in soup(["script", "style", "noscript", "template"]):
        t.decompose()
    for sel in soup.find_all("select"):
        sel.decompose()  # listas de países, fusos etc. poluem o resultado
    texts = set()
    for s in soup.stripped_strings:
        s = norm(s)
        if len(s) >= 3 and re.search(r"[A-Za-z]", s):
            texts.add(s)
    for el in soup.find_all(attrs={"placeholder": True}):
        texts.add(norm(el["placeholder"]))
    page = {"status": r.status_code, "pt": 0, "catalog_sem_traducao": [], "traducao_existe_nao_aplicada": [], "ingles_fora_do_catalogo": []}
    for s in sorted(texts):
        if s in translated_values:
            page["pt"] += 1
        elif s in cat_norm and not cat_norm[s]:
            page["catalog_sem_traducao"].append(s)
        elif s in cat_norm and cat_norm[s] and cat_norm[s] != s:
            page["traducao_existe_nao_aplicada"].append(s)
        elif EN.search(s) and not PT.search(s):
            page["ingles_fora_do_catalogo"].append(s)
        elif PT.search(s):
            page["pt"] += 1
    report[path] = page

json.dump(report, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for p, d in report.items():
    print(f"{d['status']} {p}: pt={d['pt']} sem_trad={len(d['catalog_sem_traducao'])} nao_aplicada={len(d['traducao_existe_nao_aplicada'])} ingles_fixo={len(d['ingles_fora_do_catalogo'])}")
