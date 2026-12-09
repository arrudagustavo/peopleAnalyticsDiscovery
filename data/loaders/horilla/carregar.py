"""Carrega data/out/dados.json no Horilla (Fase 3).

Roda com o Python do venv do Horilla, com o .env carregado e o cwd em runtime/
(o jeito mais simples é: tools/horilla/docker/load-data.ps1). Nunca use `python -I`
aqui: o modo isolado ignora PYTHONDONTWRITEBYTECODE e grava .pyc em upstream/.

Uso:
    python carregar.py <tools/horilla/upstream> <data/out/dados.json> [--so nucleo,presenca,...]

O núcleo (empresa, áreas, cargos, pessoas) é idempotente: busca pelo e-mail, pelo
nome da área etc. e só cria o que falta. Os módulos pulam quando já encontram os
próprios dados. Para recarregar do zero, recomece o banco (docker/README.md).
"""

import json
import os
import sys
import time

MODULOS = ["nucleo", "presenca_licencas", "recrutamento_ciclo", "desempenho_ativos_chamados", "folha"]


def main():
    upstream, caminho = sys.argv[1], sys.argv[2]
    so = None
    if "--so" in sys.argv:
        so = sys.argv[sys.argv.index("--so") + 1].split(",")
    sys.path.insert(0, os.path.abspath(upstream))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "native_settings")
    import django

    django.setup()
    import importlib

    dados = json.load(open(caminho, encoding="utf-8"))
    ctx = {}
    for nome in MODULOS:
        if so and nome not in so and nome != "nucleo":
            continue
        try:
            mod = importlib.import_module(nome)
        except ModuleNotFoundError as e:
            if e.name == nome:
                print(f"[{nome}] ainda não existe; pulado")
                continue
            raise
        t0 = time.time()
        res = mod.carregar(dados, ctx)
        print(f"[{nome}] {res} ({time.time() - t0:.1f} s)")


if __name__ == "__main__":
    main()
