"""Aplica a tradução pt-BR dos tours guiados do Horilla (spike S14).

Os tours (horilla_tour.Tour e TourStep) não passam pelo gettext: o texto em inglês
é gravado no banco pelas migrations 0002 a 0087 do upstream. Este script troca
título e descrição pelo texto de tours_pt_BR.json, mas só onde o banco ainda tem
exatamente o inglês do upstream. Assim é idempotente e não apaga o que um admin
editou na tela.

Uso (o setup.ps1 já chama, com o .env carregado e o cwd em runtime/):
    python apply_tours_ptbr.py <tools/horilla/upstream> <tours_pt_BR.json> [--dry-run]

Limite conhecido: o tour tem um texto só, não um por idioma. Depois de aplicar,
quem usa a interface em inglês vê os tours em português.
"""

import json
import os
import sys


def main():
    upstream, path = sys.argv[1], sys.argv[2]
    dry = "--dry-run" in sys.argv[3:]
    sys.path.insert(0, os.path.abspath(upstream))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "native_settings")

    import django

    django.setup()
    from django.db import transaction
    from horilla_tour.models import Tour, TourStep

    data = json.load(open(path, encoding="utf-8"))
    stats = {"trocados": 0, "ja_em_pt": 0, "editados_mantidos": 0, "tour_ausente": 0}

    def apply(qs, field, pair):
        en, pt = pair
        if not pt or en == pt:
            return
        n = qs.filter(**{field: en}).update(**{field: pt})
        stats["trocados"] += n
        if not n:
            if qs.filter(**{field: pt}).exists():
                stats["ja_em_pt"] += 1
            elif qs.exists():
                stats["editados_mantidos"] += 1

    with transaction.atomic():
        for t in data:
            tours = Tour._base_manager.filter(slug=t["slug"])
            if not tours.exists():
                stats["tour_ausente"] += 1
                continue
            apply(tours, "title", t["title"])
            apply(tours, "description", t["description"])
            for s in t["steps"]:
                steps = TourStep._base_manager.filter(tour__slug=t["slug"], sequence=s["sequence"])
                apply(steps, "title", s["title"])
                apply(steps, "description", s["description"])
        if dry:
            transaction.set_rollback(True)

    print(("[dry-run] " if dry else "") + " ".join(f"{k}={v}" for k, v in stats.items()))


if __name__ == "__main__":
    main()
