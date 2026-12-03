"""Exporta o que falta traduzir (catálogo pt_BR do Horilla e tours no banco) em lotes JSON.
Uso: python export_batches.py <upstream_dir> <sqlite_db> <out_dir>
"""
import json, os, re, sqlite3, sys

up, db, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)


def parse_po(path):
    """Lista de entradas: ctxt, id, plural, strs, flags, refs, fuzzy."""
    entries, cur, field = [], None, None

    def new():
        return {"ctxt": None, "id": "", "plural": None, "strs": {}, "flags": [], "refs": [], "fuzzy": False}

    pending = new()
    for raw in open(path, encoding="utf-8"):
        line = raw.rstrip("\n")
        if line.startswith("#~"):
            continue
        if line.startswith("#,"):
            flags = [f.strip() for f in line[2:].split(",")]
            pending["fuzzy"] = "fuzzy" in flags
            pending["flags"] = [f for f in flags if f and f != "fuzzy"]
            continue
        if line.startswith("#:"):
            pending["refs"] += line[2:].split()
            continue
        if line.startswith("#"):
            continue
        m = re.match(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[(\d+)\])?) "(.*)"$', line)
        if m:
            key, idx, val = m.groups()
            if key == "msgctxt" or (key == "msgid" and field != "ctxt"):
                if cur is not None:
                    entries.append(cur)
                cur, pending = pending, new()
            if key == "msgctxt":
                field = "ctxt"; cur["ctxt"] = val
            elif key == "msgid":
                field = "id"; cur["id"] = val
            elif key == "msgid_plural":
                field = "plural"; cur["plural"] = val
            else:
                field = ("str", int(idx or 0)); cur["strs"][int(idx or 0)] = val
        elif line.startswith('"') and cur is not None:
            v = line[1:-1]
            if field == "ctxt": cur["ctxt"] += v
            elif field == "id": cur["id"] += v
            elif field == "plural": cur["plural"] += v
            elif isinstance(field, tuple): cur["strs"][field[1]] += v
    if cur is not None:
        entries.append(cur)
    return [e for e in entries if e["id"]]


loc = os.path.join(up, "horilla", "locale", "pt_BR", "LC_MESSAGES")
missing, glossary_src = [], {}
for domain in ("django", "djangojs"):
    for e in parse_po(os.path.join(loc, f"{domain}.po")):
        translated = all(e["strs"].values()) and e["strs"] and not e["fuzzy"]
        if translated:
            glossary_src[e["id"]] = e["strs"][0]
            continue
        missing.append({
            "domain": domain, "ctxt": e["ctxt"], "msgid": e["id"], "msgid_plural": e["plural"],
            "flags": e["flags"], "fuzzy_hint": (e["strs"].get(0) or None) if e["fuzzy"] else None,
            "ref": e["refs"][0] if e["refs"] else None,
        })

GLOSS = ["Employee", "Employees", "Leave", "Leave Type", "Attendance", "Payroll", "Recruitment", "Onboarding",
         "Offboarding", "Candidate", "Stage", "Shift", "Work Type", "Department", "Job Position", "Job Role",
         "Company", "Reporting Manager", "Payslip", "Allowance", "Deduction", "Objective", "Key Result",
         "Feedback", "Asset", "Ticket", "Project", "Task", "Timesheet", "Dashboard", "Settings", "Request",
         "Approve", "Reject", "Contract", "Holiday", "Late Come", "Early Out", "Check-In", "Check-Out",
         "Overtime", "Hour Account", "Rotating Shift", "Disciplinary Action", "Skill Zone", "Interview",
         "Pipeline", "Filing Status", "Loan", "Reimbursement", "Encashment", "Bonus Point", "Badge Id",
         "Work Info", "Compensatory Leave", "Allocation", "Helpdesk", "Survey", "Meeting", "Period",
         "Exit Process", "Resignation", "Restrict Leave", "Grace Time", "Biometric", "Mail Server",
         "Automation", "Report", "Approved", "Rejected", "Requested", "Cancelled", "Create", "Filter",
         "Group By", "Export", "Import", "Action", "Actions", "Save", "Delete", "Edit"]
glossary = {k: glossary_src[k] for k in GLOSS if k in glossary_src}
glossary["Checked In Today"] = "Entradas hoje (a tradução do upstream, 'Data da entrada', está errada)"
json.dump(glossary, open(os.path.join(out, "glossary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# Lotes do catálogo, equilibrados por palavras
def chunk(items, words_of, n):
    total = sum(words_of(i) for i in items); target = total / n
    batches, cur, acc = [], [], 0
    for i in items:
        cur.append(i); acc += words_of(i)
        if acc >= target and len(batches) < n - 1:
            batches.append(cur); cur, acc = [], 0
    batches.append(cur)
    return batches

for i, e in enumerate(missing):
    e["key"] = f"c{i:05d}"
cat_batches = chunk(missing, lambda e: len(e["msgid"].split()) + 2, 3)
for n, b in enumerate(cat_batches, 1):
    json.dump(b, open(os.path.join(out, f"catalog_{n}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

con = sqlite3.connect(db)
tours = []
for tid, slug, title, desc in con.execute("select id, slug, title, description from horilla_tour_tour order by id"):
    steps = [{"sequence": s, "title": t, "description": d} for s, t, d in con.execute(
        "select sequence, title, description from horilla_tour_tourstep where tour_id=? order by sequence, id", (tid,))]
    tours.append({"slug": slug, "title": title, "description": desc, "steps": steps})
tw = lambda t: len((t["title"] + " " + t["description"]).split()) + sum(len((s["title"] + " " + s["description"]).split()) for s in t["steps"])
tour_batches = chunk(tours, tw, 3)
for n, b in enumerate(tour_batches, 1):
    json.dump(b, open(os.path.join(out, f"tours_{n}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("faltando no catálogo:", len(missing), "(fuzzy:", sum(1 for e in missing if e["fuzzy_hint"]), ")")
print("lotes do catálogo:", [len(b) for b in cat_batches], [sum(len(e["msgid"].split()) for e in b) for b in cat_batches])
print("lotes de tours:", [len(b) for b in tour_batches], [sum(tw(t) for t in b) for b in tour_batches])
print("glossário:", len(glossary))
print("slugs duplicados:", len(tours) - len({t["slug"] for t in tours}))
