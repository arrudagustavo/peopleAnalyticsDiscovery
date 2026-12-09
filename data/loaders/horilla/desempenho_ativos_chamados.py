"""Desempenho (pms), ativos (asset), chamados (helpdesk) e contratos (payroll.Contract).

Usa o ctx do núcleo (ctx["empresa"], ctx["emp"], ctx["dept"], ctx["cargo"], ctx["papel"]).
Idempotente: cada registro é buscado pela chave natural antes de criar.

Decisões (detalhes no relatório da fase):
- Tudo é gravado com save() dos modelos, para valerem as regras do Horilla (progresso do
  objetivo = média dos resultados-chave, status do ativo derivado das unidades, contrato que
  vence vira "expired"). Nada de bulk_create: são poucos milhares de linhas e os saves
  disparam essas regras. Nenhum desses saves manda e-mail ou notificação (só as views mandam).
- Datas com auto_now_add (abertura do chamado, data da alocação) são corrigidas depois com
  .update(), o mesmo que o gerador de demonstração do upstream faz.
- Não gera holerites: ficam no módulo folha.py, que usa estes contratos.
"""

import unicodedata
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

STATUS_OBJ = {"No prazo": "On Track", "Em risco": "At Risk", "Atrasado": "Behind", "Concluído": "Closed"}
STATUS_FB = {"Não iniciado": "Not Started", "Em andamento": "On Track", "Concluído": "Closed"}
PRIORIDADE = {"Baixa": "low", "Média": "medium", "Alta": "high"}
# O Horilla não separa "Resolvido" de "Fechado": os dois viram resolved (lacuna registrada)
STATUS_CHAMADO = {"Novo": "new", "Em andamento": "in_progress", "Aguardando": "on_hold", "Resolvido": "resolved",
                  "Fechado": "resolved", "Cancelado": "canceled"}
PERGUNTAS = [
    ("Quais foram as principais entregas no período?", "1"),
    ("Como você avalia o desempenho geral no período?", "2"),
    ("Os objetivos combinados para o período foram atingidos?", "3"),
    ("O que deve ser desenvolvido no próximo período?", "1"),
]
MODELO_PERGUNTAS = "Avaliação semestral (gestor → colaborador)"


def _d(s):
    return date.fromisoformat(s) if s else None


def _dt(d):
    return timezone.make_aware(datetime.combine(d, time(9, 0)))


def _sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _gc(model, defaults=None, **kw):
    obj = model._base_manager.filter(**kw).first()
    if obj:
        return obj, False
    obj = model(**kw, **(defaults or {}))
    obj.save()
    return obj, True


def carregar(dados, ctx):
    criados = {}

    def conta(k, c=True):
        criados[k] = criados.get(k, 0) + (1 if c else 0)

    pessoas = {p["id"]: p for p in dados["colaboradores"]}
    with transaction.atomic():
        _desempenho(dados, ctx, pessoas, conta)
    with transaction.atomic():
        _ativos(dados, ctx, pessoas, conta)
    with transaction.atomic():
        _chamados(dados, ctx, pessoas, conta)
    with transaction.atomic():
        _contratos(dados, ctx, pessoas, conta)
    return criados


# ---------------------------------------------------------------- desempenho
def _desempenho(dados, ctx, pessoas, conta):
    from pms.models import (EmployeeKeyResult, EmployeeObjective, Feedback, KeyResult, Objective,
                            Period, Question, QuestionTemplate)

    empresa, emp = ctx["empresa"], ctx["emp"]
    pa = dados["periodo_avaliacao"]
    ini, fim = _d(pa["inicio"]), _d(pa["fim"])
    periodo, c = _gc(Period, defaults={"start_date": ini, "end_date": fim}, period_name=pa["nome"])
    periodo.company_id.add(empresa)
    conta("periodos de avaliacao", c)
    duracao = (fim - ini).days  # o Horilla calcula o fim do objetivo como início + duração

    # Objetivo e resultado-chave são "modelos" compartilhados; cada pessoa recebe a sua cópia
    objetivos, krs = {}, {}
    for o in dados["objetivos"]:
        if o["titulo"] not in objetivos:
            ob, c = _gc(Objective, title=o["titulo"], defaults={
                "description": f"Objetivo do período {pa['nome']}.", "duration_unit": "days",
                "duration": duracao, "company_id": empresa})
            objetivos[o["titulo"]] = ob
            conta("objetivos (modelos)", c)
        for k in o["resultados_chave"]:
            if k["titulo"] not in krs:
                kr, c = _gc(KeyResult, title=k["titulo"], defaults={
                    "description": k["titulo"], "progress_type": "%", "target_value": 100,
                    "duration": duracao, "company_id": empresa})
                krs[k["titulo"]] = kr
                conta("resultados-chave (modelos)", c)

    gestores = {}
    for o in dados["objetivos"]:
        g = pessoas[o["colaborador"]]["gestor"]
        if g:
            gestores.setdefault(o["titulo"], set()).add(emp[g].pk)

    for o in dados["objetivos"]:
        e, ob = emp[o["colaborador"]], objetivos[o["titulo"]]
        status = STATUS_OBJ[o["status"]]
        eo = EmployeeObjective._base_manager.filter(employee_id=e, objective_id=ob).first()
        if eo is None:
            eo = EmployeeObjective(employee_id=e, objective_id=ob, objective=ob.title,
                                   objective_description=ob.description, start_date=ini,
                                   end_date=fim, status=status)
            eo.save()
            conta("objetivos por colaborador")
        for k in o["resultados_chave"]:
            kr = krs[k["titulo"]]
            if EmployeeKeyResult._base_manager.filter(employee_objective_id=eo, key_result_id=kr).exists():
                continue
            if k["progresso"] >= 100:
                st = "Closed"
            elif k["progresso"] == 0:
                st = "Not Started"
            else:
                st = status if status != "Closed" else "On Track"
            # save() calcula o progresso (atual/meta) e recalcula o do objetivo (média dos KRs)
            ekr = EmployeeKeyResult(employee_objective_id=eo, key_result_id=kr, progress_type="%",
                                    start_value=0, current_value=k["progresso"], target_value=100,
                                    start_date=ini, end_date=fim, status=st)
            ekr.save()
            conta("resultados-chave por colaborador")
    for titulo, ids in gestores.items():
        objetivos[titulo].managers.add(*ids)

    # Feedback do gestor: o Horilla exige um modelo de perguntas
    modelo, c = _gc(QuestionTemplate, question_template=MODELO_PERGUNTAS)
    modelo.company_id.add(empresa)
    conta("modelos de perguntas", c)
    for texto, tipo in PERGUNTAS:
        _, c = _gc(Question, defaults={"question_type": tipo}, question=texto, template_id=modelo)
        conta("perguntas", c)
    for f in dados["feedbacks"]:
        e, g = emp[f["colaborador"]], emp[f["gestor"]]
        if Feedback._base_manager.filter(employee_id=e, manager_id=g, review_cycle=f["titulo"]).exists():
            continue
        fb = Feedback(review_cycle=f["titulo"], employee_id=e, manager_id=g, question_template_id=modelo,
                      status=STATUS_FB[f["status"]], start_date=ini, end_date=fim)
        fb.save()
        conta("feedbacks")


# ---------------------------------------------------------------- ativos
def _ativos(dados, ctx, pessoas, conta):
    from asset.models import Asset, AssetAssignment, AssetCategory, AssetItem

    empresa, emp = ctx["empresa"], ctx["emp"]
    # O gerador não diz quem entregou o ativo; o campo é obrigatório. Usa a liderança de Infraestrutura.
    area_infra = next(a["id"] for a in dados["areas"] if a["nome"] == "Infraestrutura")
    infra = [p for p in dados["colaboradores"] if p["area"] == area_infra and p["ativo"]]
    entregue_por = emp[max(infra, key=lambda p: p["salario"])["id"]]

    categorias = {}
    for nome in sorted({a["categoria"] for a in dados["ativos"]}):
        cat, c = _gc(AssetCategory, asset_category_name=nome,
                     defaults={"asset_category_description": f"Ativos da categoria {nome}."})
        cat.company_id.add(empresa)
        categorias[nome] = cat
        conta("categorias de ativo", c)

    for a in dados["ativos"]:
        ativo = Asset._base_manager.filter(asset_tracking_id=a["serie"]).first()
        if ativo is None:
            ativo = Asset(asset_name=a["modelo"], asset_tracking_id=a["serie"],
                          asset_description=f"Patrimônio {a['id']}", asset_purchase_date=_d(a["compra"]),
                          asset_purchase_cost=a["valor"], asset_category_id=categorias[a["categoria"]],
                          asset_status="Available", quantity=1)
            ativo.save()  # cria a unidade (AssetItem) com o mesmo número de série
            conta("ativos")
        item = AssetItem._base_manager.filter(asset_id=ativo).first()
        if a["status"] == "Em uso":
            if not AssetAssignment._base_manager.filter(asset_id=ativo, return_date__isnull=True).exists():
                al = AssetAssignment(asset_id=ativo, asset_item_id=item,
                                     assigned_to_employee_id=emp[a["com"]], assigned_by_employee_id=entregue_por)
                al.save()
                # assigned_date é auto_now_add: grava a data real da entrega
                AssetAssignment._base_manager.filter(pk=al.pk).update(
                    assigned_date=_d(a["desde"]), created_at=_dt(_d(a["desde"])))
                conta("alocacoes")
            if item.status != "In use":
                item.status = "In use"
                item.save()  # o ativo passa a "In use", como no fluxo de alocação da tela
        elif a["status"] == "Em manutenção" and item.status != "Damaged":
            # Sem status de manutenção no Horilla: a unidade fica "Damaged" e o ativo "Not-Available"
            item.status = "Damaged"
            item.save()


# ---------------------------------------------------------------- chamados
def _chamados(dados, ctx, pessoas, conta):
    from helpdesk.models import Ticket, TicketType

    empresa, emp, dept = ctx["empresa"], ctx["emp"], ctx["dept"]
    tipos = {}
    for nome in sorted({c["tipo"] for c in dados["chamados"]}):
        prefixo = _sem_acento(nome)[:3].upper()
        tt, c = _gc(TicketType, title=nome, defaults={"type": "service_request", "prefix": prefixo,
                                                       "company_id": empresa})
        tipos[nome] = tt
        conta("tipos de chamado", c)

    for ch in dados["chamados"]:
        solicitante, aberto = emp[ch["solicitante"]], _d(ch["aberto_em"])
        tt = tipos[ch["tipo"]]
        # Chave natural: solicitante + tipo + título + data de abertura
        if Ticket._base_manager.filter(employee_id=solicitante, ticket_type=tt, title=ch["titulo"],
                                       created_date=aberto).exists():
            continue
        area_resp = pessoas[ch["responsavel"]]["area"]
        t = Ticket(title=ch["titulo"], employee_id=solicitante, ticket_type=tt, description=ch["descricao"],
                   priority=PRIORIDADE[ch["prioridade"]], assigning_type="department",
                   raised_on=str(dept[area_resp].pk), deadline=_d(ch["prazo"]),
                   status=STATUS_CHAMADO[ch["status"]])
        t.save()
        t.assigned_to.set([emp[ch["responsavel"]]])
        # created_date é auto_now_add; resolved_date vem do gerador (só para resolvidos e fechados)
        resolvido = _d(ch["resolvido_em"]) if ch.get("resolvido_em") else None
        Ticket._base_manager.filter(pk=t.pk).update(created_date=aberto, created_at=_dt(aberto), resolved_date=resolvido)
        conta("chamados")


# ---------------------------------------------------------------- contratos
def _segmentos(p, eventos, hoje, fim_atual):
    """Lista de contratos (início, fim, tipo, salário, função, situação, nota) de uma pessoa."""
    segs = []
    motivo = next((e.get("motivo") for e in eventos if e["tipo"] == "desligamento"), None) or "motivo não informado"
    if p.get("readmissao"):
        # Vínculo anterior ao desligamento; o gerador não guarda o salário de então
        segs.append([_d(p["admissao"]), _d(p["desligamento"]), p["tipo_contrato"], p["salario"], None,
                     "terminated", f"Encerrado por desligamento ({motivo}); depois houve readmissão."])
    inicio = _d(p.get("readmissao") or p["admissao"])
    mudancas = sorted((e for e in eventos if e["tipo"] in ("promocao", "mudanca_contrato")), key=lambda e: e["data"])
    validas = [e for e in mudancas if _d(e["data"]) > inicio]
    inconsistentes = len(mudancas) - len(validas)

    if p["ativo"]:
        fim, situacao, nota = fim_atual, "active", "Contrato vigente."
    else:
        fim, situacao, nota = _d(p["desligamento"]), "terminated", f"Encerrado por desligamento ({motivo})."
    tipo, sal, funcao = p["tipo_contrato"], p["salario"], None
    atuais = []
    for e in reversed(validas):
        d = _d(e["data"])
        atuais.insert(0, [d, fim, tipo, sal, funcao, situacao, nota])
        fim, situacao = d - timedelta(days=1), "expired"
        if e["tipo"] == "promocao":
            sal, funcao = e["salario_anterior"], e["de"]
            nota = f"Encerrado por promoção ({e['de']} → {e['para']})."
        else:
            tipo = e["de"]
            nota = f"Encerrado por mudança de contrato ({e['de']} → {e['para']})."
    atuais.insert(0, [inicio, fim, tipo, sal, funcao, situacao, nota])
    return segs + atuais, inconsistentes


def _contratos(dados, ctx, pessoas, conta):
    from payroll.models.models import Contract

    emp, papel = ctx["emp"], ctx.get("papel", {})
    hoje = _d(dados["meta"]["hoje"])
    eventos = {}
    for e in dados["eventos"]:
        eventos.setdefault(e["colaborador"], []).append(e)

    for p in dados["colaboradores"]:
        e = emp[p["id"]]
        wi = getattr(e, "employee_work_info", None)
        fim_atual = wi.contract_end_date if (wi and p["tipo_contrato"] in ("PJ", "Estágio")) else None
        segs, inconsistentes = _segmentos(p, eventos.get(p["id"], []), hoje, fim_atual)
        existentes = list(Contract._base_manager.filter(employee_id=e))
        for i, (ini, fim, tipo, sal, funcao, situacao, nota) in enumerate(segs):
            c = next((x for x in existentes if x.contract_start_date == ini), None)
            novo = c is None
            if novo and i == len(segs) - 1:
                # O signal do Horilla já criou um contrato "<nome>'s Contract" (hoje, salário 0) no núcleo:
                # aproveita esse registro como o contrato atual em vez de duplicar
                c = next((x for x in existentes if x.contract_name.endswith("'s Contract")), None)
            if c is not None and not novo and c.contract_name.startswith("Contrato "):
                continue  # já carregado antes
            reaproveitado = c is not None
            if c is None:
                c = Contract(employee_id=e)
            c.contract_name = f"Contrato {tipo} – {e.employee_first_name} {e.employee_last_name}"
            c.contract_start_date, c.contract_end_date = ini, fim
            c.wage_type, c.pay_frequency, c.wage = "monthly", "monthly", float(sal)
            c.notice_period_in_days = 30
            c.note = f"Tipo de contrato: {tipo}. {nota}"
            c.job_role = papel.get((p["cargo"], funcao)) if funcao else None
            c.contract_status = "active" if situacao == "active" else "expired"
            c.save()  # com fim no passado o save() força "expired"
            if situacao == "terminated":
                # O Horilla não grava "terminated" com fim no passado; para desligamento é o status certo
                Contract._base_manager.filter(pk=c.pk).update(contract_status="terminated")
            conta("contratos (ajustado o do signal)" if reaproveitado else "contratos (novos)")
            if inconsistentes and i == len(segs) - 1:
                # Promoção/mudança com data anterior à admissão: não dá para partir o contrato
                conta("eventos de contrato ignorados (data antes da admissão)")
