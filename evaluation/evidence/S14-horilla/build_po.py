"""Monta custom/locale/pt_BR/LC_MESSAGES/{django,djangojs}.po e custom/tours/tours_pt_BR.json.
Uso: python build_po.py <scratch s14> <tools/horilla> [lotes do catálogo, ex.: 1 2 3]
"""
import json, os, re, sys

S, H = sys.argv[1], sys.argv[2]
batches = sys.argv[3:] or ["1", "2", "3"]
src = open(os.path.join(S, "export_batches.py"), encoding="utf-8").read()
ns = {}
exec(src[src.index("def parse_po"):src.index("loc = os.path.join")], {"re": re, "os": os}, ns)
parse_po = ns["parse_po"]
UP = os.path.join(H, "upstream", "horilla", "locale", "pt_BR", "LC_MESSAGES")
upstream = {d: parse_po(os.path.join(UP, f"{d}.po")) for d in ("django", "djangojs")}

entries = {"django": {}, "djangojs": {}}  # (ctxt, msgid) -> dict
PH = re.compile(r"%\([^)]+\)[sdr]|%[sd%]|\{[^{}]*\}|<[^>]+>")
problems = []


def add(domain, ctxt, msgid, plural, flags, strs, origin):
    k = (ctxt, msgid)
    if not isinstance(strs, list):
        strs = [strs]
    if plural and len(strs) == 1:
        strs = [strs[0], strs[0]]
    for i, s in enumerate(strs):
        base = msgid if i == 0 or not plural else plural
        if sorted(PH.findall(base)) != sorted(PH.findall(s)):
            problems.append((origin, msgid[:60], s[:60]))
    entries[domain][k] = {"ctxt": ctxt, "msgid": msgid, "plural": plural, "flags": flags, "strs": strs, "origin": origin}


# 1) mensagens sem tradução ou fuzzy no upstream
for n in batches:
    inp = json.load(open(os.path.join(S, f"catalog_{n}.json"), encoding="utf-8"))
    out = json.load(open(os.path.join(S, f"catalog_{n}.out.json"), encoding="utf-8"))
    for e in inp:
        if e["key"] not in out:
            problems.append(("faltou", e["key"], e["msgid"][:60])); continue
        add(e["domain"], e["ctxt"], e["msgid"], e["msgid_plural"], e["flags"], out[e["key"]], "nova")

# 2) traduções do upstream com termo errado (revisadas à mão)
fix = json.load(open(os.path.join(S, "fix_1.json"), encoding="utf-8"))
fout = json.load(open(os.path.join(S, "fix_1.out.json"), encoding="utf-8"))
for e in fix:
    add(e["domain"], e["ctxt"], e["msgid"], e["msgid_plural"], e["flags"], fout[e["key"]], "correcao")

# 3) correções pontuais de rótulos curtos, onde o msgid já existe traduzido no upstream
LABELS = {
    "Checked In Today": "Entradas hoje", "Feedback": "Feedback", "Action": "Ação", "Actions": "Ações",
    "Delete": "Excluir", "Export": "Exportar", "Import": "Importar", "Approved": "Aprovado", "Task": "Tarefa",
    "Asset": "Ativo", "Leave Type": "Tipo de licença", "Key Result": "Resultado-chave",
    # rótulos citados nos tours, que o upstream traduz errado
    "Employee Shift": "Turno do funcionário", "Allocated Shift Requests": "Solicitações de turno atribuídas",
    "Resume Shortlisting": "Triagem de currículos", "Rotating Work Type": "Tipo de trabalho rotativo",
    "Archive": "Arquivar", "View Template": "Ver modelo", "New": "Novo", "Fine": "Multa",
    "Self Feedback": "Feedback próprio", "Validate": "Validar", "Survey Templates": "Modelos de questionário",
    "Questions": "Questões", "Bulk Mail": "E-mail em massa",
}
for d, lst in upstream.items():
    for e in lst:
        if e["id"] in LABELS and e["ctxt"] is None and not e["plural"] and (None, e["id"]) not in entries[d]:
            if e["strs"].get(0) != LABELS[e["id"]]:
                add(d, None, e["id"], None, e["flags"], LABELS[e["id"]], "correcao")

# 4) textos novos do override de tourController.js (não existem no upstream)
for msgid, pt in {
    "Next": "Próximo", "Previous": "Anterior", "Done": "Concluir", "{{current}} of {{total}}": "{{current}} de {{total}}",
    "Product Tours": "Tours do produto", "No tours available for this page.": "Nenhum tour disponível para esta página.",
}.items():
    if (None, msgid) not in entries["djangojs"]:
        add("djangojs", None, msgid, None, [], pt, "nova")

HEADER = '''# Catálogo pt-BR próprio do peopleAnalyticsDiscovery (spike S14), sobreposto ao do Horilla 2.4.0.
# Gerado; só traz mensagens que faltavam, estavam fuzzy ou estavam erradas no upstream.
# Tradução feita com apoio de IA e revisão por amostragem: veja scenarios/S14-*/result.md.
msgid ""
msgstr ""
"Project-Id-Version: horilla-custom-pt-br\\n"
"Language: pt_BR\\n"
"MIME-Version: 1.0\\n"
"Content-Type: text/plain; charset=UTF-8\\n"
"Content-Transfer-Encoding: 8bit\\n"
"Plural-Forms: nplurals=2; plural=(n > 1);\\n"
'''

dest = os.path.join(H, "custom", "locale", "pt_BR", "LC_MESSAGES")
os.makedirs(dest, exist_ok=True)
stats = {}
for d, ents in entries.items():
    lines = [HEADER]
    for k in sorted(ents, key=lambda k: (k[1], k[0] or "")):
        e = ents[k]
        if e["flags"]:
            lines.append("#, " + ", ".join(e["flags"]))
        if e["ctxt"] is not None:
            lines.append(f'msgctxt "{e["ctxt"]}"')
        lines.append(f'msgid "{e["msgid"]}"')
        if e["plural"]:
            lines.append(f'msgid_plural "{e["plural"]}"')
            for i, s in enumerate(e["strs"]):
                lines.append(f'msgstr[{i}] "{s}"')
        else:
            lines.append(f'msgstr "{e["strs"][0]}"')
        lines.append("")
    open(os.path.join(dest, f"{d}.po"), "w", encoding="utf-8", newline="\n").write("\n".join(lines))
    stats[d] = {o: sum(1 for e in ents.values() if e["origin"] == o) for o in ("nova", "correcao")}

# Tours
tours = []
for n in ("1", "2", "3"):
    p_in, p_out = os.path.join(S, f"tours_{n}.json"), os.path.join(S, f"tours_{n}.out.json")
    if not os.path.exists(p_out):
        print("tours: falta", p_out); continue
    tin, tout = json.load(open(p_in, encoding="utf-8")), json.load(open(p_out, encoding="utf-8"))
    for a, b in zip(tin, tout):
        assert a["slug"] == b["slug"] and len(a["steps"]) == len(b["steps"]), a["slug"]
        steps = []
        for sa, sb in zip(a["steps"], b["steps"]):
            assert sa["sequence"] == sb["sequence"]
            for f in ("title", "description"):
                if sorted(re.findall(r"<[^>]+>|\{[^{}]*\}", sa[f])) != sorted(re.findall(r"<[^>]+>|\{[^{}]*\}", sb[f])):
                    problems.append(("tour", a["slug"], sa["sequence"], f))
            steps.append({"sequence": sa["sequence"], "title": [sa["title"], sb["title"]],
                          "description": [sa["description"], sb["description"]]})
        tours.append({"slug": a["slug"], "title": [a["title"], b["title"]],
                      "description": [a["description"], b["description"]], "steps": steps})
if tours:
    tdir = os.path.join(H, "custom", "tours")
    os.makedirs(tdir, exist_ok=True)
    json.dump(tours, open(os.path.join(tdir, "tours_pt_BR.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=1)

print("po:", stats, "tours:", len(tours), "passos:", sum(len(t["steps"]) for t in tours))
print("problemas:", len(problems))
for p in problems[:40]:
    print("  ", p)
