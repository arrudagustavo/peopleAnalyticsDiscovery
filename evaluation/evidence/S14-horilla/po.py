"""Leitor mínimo de .po (msgctxt, msgid, msgid_plural, msgstr[n], flags)."""
import ast


def ler(caminho):
    entradas, atual, campo = [], None, None

    def fecha():
        if atual and "msgid" in atual:
            entradas.append(atual)

    for linha in open(caminho, encoding="utf-8"):
        linha = linha.rstrip("\n")
        if not linha.strip():
            fecha(); atual, campo = None, None; continue
        if linha.startswith("#,"):
            if atual and "msgid" in atual:
                fecha(); atual = None
            atual = atual or {}
            atual["flags"] = linha[2:].strip()
            continue
        if linha.startswith("#"):
            continue
        if linha.startswith('"'):
            atual[campo] += ast.literal_eval(linha)
            continue
        chave, _, valor = linha.partition(" ")
        if chave in ("msgctxt",) and atual and "msgid" in atual:
            fecha(); atual = None
        atual = atual or {}
        campo = chave
        atual[campo] = ast.literal_eval(valor)
    fecha()
    return entradas


def chave(e):
    return (e.get("msgctxt"), e["msgid"])


def traducao(e):
    """Primeira forma traduzida, ou '' se vazia/fuzzy."""
    if "fuzzy" in e.get("flags", ""):
        return ""
    return e.get("msgstr", e.get("msgstr[0]", ""))
