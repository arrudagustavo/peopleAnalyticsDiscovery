"""Recrutamento, onboarding, offboarding e histórico de vínculo no Horilla.

Usa o ctx do núcleo (empresa, emp, dept, cargo, papel). Tudo por save() do próprio
Horilla, para valer os signals e regras de modelo (etapas criadas na vaga, candidato
movido para "reprovados", etapas de desligamento criadas no Offboarding). Só as datas
de criação (created_at, auto_now_add) são ajustadas depois por .update(), porque os
painéis filtram por elas e o save() sempre grava "agora". Nenhum bulk_create: o volume
é pequeno (centenas de linhas) e os signals importam.

Idempotente: cada objeto tem chave natural (vaga = cargo + abertura, que é o
unique_together do Horilla; candidato = e-mail + vaga; desligamento = colaborador) e
é pulado se já existir.

Decisões e lacunas estão comentadas onde acontecem e resumidas em LACUNAS.
"""

from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

GENERO = {"feminino": "female", "masculino": "male", "outro": "other"}

# Etapas do gerador -> (tipo de etapa do Horilla, sequência)
TIPO_ETAPA = {
    "Inscrição": ("applied", 0),
    "Triagem": ("initial", 1),
    "Entrevista com RH": ("interview", 2),
    "Entrevista técnica": ("interview", 3),
    # O Horilla não tem tipo "proposta"; a proposta vai em offer_letter_status=sent
    "Proposta": ("interview", 4),
    "Contratado": ("shortlisted", 5),
}
ETAPA_REPROVADOS = "Reprovados"

# Origem do gerador -> (source, referral_source, referral_source_other)
# source: "application" = formulário público de vagas; "software" = cadastrado pelo RH
ORIGEM = {
    "Site de carreiras": ("application", "company_career_site", None),
    "Portal de vagas": ("software", "job_board", None),
    "LinkedIn": ("software", "social_media", None),
    "Indicação": ("software", "employee_referral", None),
    "Banco de talentos": ("software", "other", "Banco de talentos"),
}

ONB_TITULO = "Admissões recentes (integração)"
ONB_ETAPAS = ["Documentação", "Equipamentos e acessos", "Integração", "Acompanhamento"]
ONB_FINAL = "Concluído"
ONB_STATUS = {"concluida": "done", "em_andamento": "ongoing", "pendente": "todo"}

OFF_TITULO = "Desligamentos"
# Tipo de etapa do Horilla -> título em pt-BR (etapas criadas pelo Offboarding.save)
OFF_ETAPAS = {
    "notice_period": "Aviso prévio",
    "interview": "Entrevista de saída",
    "handover": "Devolução",
    "fnf": "Rescisão",
    "other": "Despedida",
    "archived": "Arquivado",
}
OFF_ETAPA_GERADOR = {"Aviso prévio": "notice_period", "Entrevista de saída": "interview",
                     "Devolução": "handover", "Rescisão": "fnf"}
STATUS_TAREFA_OFF = {"Concluída": "completed", "Em andamento": "in_progress", "Travada": "stuck", "A fazer": "todo"}
TIPO_DESLIG = {
    "pedido_demissao": "Pedido de demissão",
    "sem_justa_causa": "Dispensa sem justa causa",
    "termino_contrato": "Término de contrato",
    "acordo": "Acordo entre as partes",
}

LACUNAS = [
    "Vaga: sem campo para código externo; vai no texto da descrição, sem unicidade (o código duplicado passa).",
    "Vaga: sem tipo de etapa 'Proposta'; usa tipo entrevista e offer_letter_status=sent.",
    "Candidato reprovado: o Horilla move para a etapa Reprovados e perde a etapa alcançada; ela fica no texto da reprovação.",
    "Candidato: sem campo para pretensão salarial.",
    "Candidato por indicação: o gerador não diz quem indicou; referral fica vazio.",
    "Candidato contratado em vaga aberta: o gerador não dá data de admissão; joining_date fica vazio.",
    "Candidato contratado não vira colaborador: o gerador não liga candidatos a colaboradores.",
    "Onboarding: o Horilla só faz onboarding de candidato; os colaboradores recentes entram como candidatos de uma vaga própria, sem vínculo com o cadastro (vinculados, sumiriam dos painéis).",
    "Onboarding: tarefas sem prazo e sem responsável por pessoa (só gestores por tarefa/etapa).",
    "Desligamento: entrevista de saída sem campos para nota e recomendação; vão no texto do motivo de saída.",
    "Desligamento: o gráfico mensal do offboarding só conta cartas de demissão (pedido de demissão).",
    "Readmissão: um vínculo por pessoa; o desligamento anterior de readmitidos não entra no turnover.",
    "Promoção e mudança de contrato: só no log de auditoria da ficha de trabalho, fora de painéis e relatórios.",
]


def _quando(d, h=time(9, 0)):
    """Data do gerador -> datetime com fuso, para created_at e afins."""
    if isinstance(d, str):
        d = date.fromisoformat(d)
    return timezone.make_aware(datetime.combine(d, h))


def _data_criacao(obj, d):
    type(obj)._base_manager.filter(pk=obj.pk).update(created_at=_quando(d))


def carregar(dados, ctx):
    criados = {}

    def conta(k, c=True):
        # c: True/False (criou ou não) ou a quantidade criada
        n = c if isinstance(c, int) and not isinstance(c, bool) else int(bool(c))
        criados[k] = criados.get(k, 0) + n

    hoje = date.fromisoformat(dados["meta"]["hoje"])
    with transaction.atomic():
        vagas = _recrutamento(dados, ctx, hoje, conta)
        _onboarding(dados, ctx, hoje, conta)
        _offboarding(dados, ctx, hoje, conta)
        _historico_vinculo(dados, ctx, conta)
    criados["vagas (total)"] = len(vagas)
    return criados


# ---------------------------------------------------------------- recrutamento

def _etapas_da_vaga(rec, nomes, gestor):
    """Cria/renomeia as etapas da vaga. O signal do Horilla já cria Applied e Initial."""
    from recruitment.models import Stage

    etapas = {}
    for nome in nomes:
        tipo, seq = TIPO_ETAPA[nome]
        st = Stage._base_manager.filter(recruitment_id=rec, stage=nome).first()
        if st is None and tipo in ("applied", "initial"):
            # Reaproveita a etapa criada pelo signal (Applied/Initial)
            st = Stage._base_manager.filter(recruitment_id=rec, stage_type=tipo).first()
            if st is not None:
                st.stage = nome
                st.sequence = seq
                st.save()
        if st is None:
            st = Stage(recruitment_id=rec, stage=nome, stage_type=tipo, sequence=seq)
            st.save()
            if tipo == "interview" and gestor is not None:
                st.stage_managers.add(gestor)
        etapas[nome] = st
    rep = Stage._base_manager.filter(recruitment_id=rec, stage_type="cancelled").first()
    if rep is None:
        rep = Stage(recruitment_id=rec, stage=ETAPA_REPROVADOS, stage_type="cancelled", sequence=50)
        rep.save()
    etapas[ETAPA_REPROVADOS] = rep
    return etapas


def _recrutamento(dados, ctx, hoje, conta):
    from onboarding.models import OnboardingStage
    from recruitment.models import (Candidate, InterviewSchedule, Recruitment, RejectedCandidate,
                                    RejectReason)

    empresa = ctx["empresa"]

    motivos = {}
    for m in sorted({c["motivo_reprovacao"] for c in dados["candidatos"] if c["motivo_reprovacao"]}):
        rr = RejectReason._base_manager.filter(title=m).first()
        if rr is None:
            rr = RejectReason(title=m[:50], company_id=empresa)
            rr.save()
            conta("motivos de reprovação")
        motivos[m] = rr

    vagas = {}
    for v in dados["vagas"]:
        jp = ctx["cargo"][v["cargo"]]
        inicio = date.fromisoformat(v["abertura"])
        fim = date.fromisoformat(v["fechamento"]) if v["fechamento"] else None
        gestor = ctx["emp"].get(v["gestor"])
        rec = Recruitment._base_manager.filter(job_position_id=jp, start_date=inicio).first()
        if rec is None:
            rec = Recruitment(
                title=v["titulo"][:50],
                description=f"{v['descricao']}\n\nCódigo no sistema externo: {v['codigo_externo']}",
                job_position_id=jp,
                vacancy=v["quantidade"],
                company_id=empresa,
                start_date=inicio,
                end_date=fim,
                closed=v["status"] == "fechada",
                is_published=v["status"] == "aberta",
            )
            rec.save()
            rec.set_vacancy_lines({jp: v["quantidade"]})
            if gestor is not None:
                rec.recruitment_managers.add(gestor)
            _data_criacao(rec, inicio)
            conta("vagas")
            # O signal do onboarding cria a etapa "Initial" em toda vaga
            OnboardingStage._base_manager.filter(recruitment_id=rec, stage_title="Initial").update(stage_title="Inicial")
        vagas[v["id"]] = (rec, _etapas_da_vaga(rec, v["etapas"], gestor), v)

    for c in dados["candidatos"]:
        rec, etapas, v = vagas[c["vaga"]]
        cand = Candidate._base_manager.filter(email=c["email"], recruitment_id=rec).first()
        if cand is not None:
            continue
        fonte, como, outro = ORIGEM[c["origem"]]
        reprovado = c["status"] == "reprovado"
        contratado = c["status"] == "contratado"
        # Data de admissão só existe para vaga fechada (fechamento da vaga)
        admissao = date.fromisoformat(v["fechamento"]) if contratado and v["fechamento"] else None
        if c["etapa"] == "Proposta":
            oferta = "rejected" if reprovado else "sent"
        elif contratado:
            oferta = "joined" if admissao and admissao <= hoje else "accepted"
        else:
            oferta = "not_sent"
        cand = Candidate(
            name=f"{c['nome']} {c['sobrenome']}"[:100],
            email=c["email"],
            mobile=c["telefone"][:15],
            gender=GENERO[c["genero"]],
            recruitment_id=rec,
            job_position_id=rec.job_position_id,
            stage_id=etapas[ETAPA_REPROVADOS] if reprovado else etapas[c["etapa"]],
            source=fonte,
            referral_source=como,
            referral_source_other=outro,
            # Caminho de currículo fictício: o campo é obrigatório e não há arquivo
            resume="recruitment/resume/curriculo-ficticio.pdf",
            joining_date=admissao,
            hired_date=admissao,
            country="Brazil",
        )
        cand.save()
        Candidate._base_manager.filter(pk=cand.pk).update(
            offer_letter_status=oferta, created_at=_quando(c["candidatura"]),
            last_updated=max([date.fromisoformat(c["candidatura"])]
                             + [min(date.fromisoformat(e["data"]), hoje) for e in c["entrevistas"]]),
        )
        conta("candidatos")
        if contratado:
            conta("candidatos contratados")
        if reprovado:
            rc = RejectedCandidate(candidate_id=cand, description=f"Reprovado(a) na etapa {c['etapa']}.")
            rc.save()
            rc.reject_reason_id.add(motivos[c["motivo_reprovacao"]])
            _data_criacao(rc, cand_ultima_data(c, hoje))
            conta("candidatos reprovados")
        ultima = None
        for e in c["entrevistas"]:
            d = date.fromisoformat(e["data"])
            h = datetime.strptime(e["hora"], "%H:%M").time()
            iv = InterviewSchedule(candidate_id=cand, interview_date=d, interview_time=h,
                                   description=f"Entrevista do processo {rec.title}.", completed=d < hoje)
            iv.save()
            entrevistador = ctx["emp"].get(e["entrevistador"])
            if entrevistador is not None:
                iv.employee_id.add(entrevistador)
            _data_criacao(iv, min(date.fromisoformat(c["candidatura"]) + timedelta(days=1), d))
            conta("entrevistas")
            if d >= hoje:
                conta("entrevistas futuras")
            ultima = _quando(d, h) if ultima is None or _quando(d, h) > ultima else ultima
        if ultima is not None:
            Candidate._base_manager.filter(pk=cand.pk).update(schedule_date=ultima)
    return vagas


def cand_ultima_data(c, hoje):
    """Data aproximada da reprovação: última entrevista passada ou a candidatura."""
    datas = [date.fromisoformat(e["data"]) for e in c["entrevistas"] if date.fromisoformat(e["data"]) <= hoje]
    return max(datas) if datas else date.fromisoformat(c["candidatura"])


# ------------------------------------------------------------------ onboarding

def _onboarding(dados, ctx, hoje, conta):
    """Colaboradores recentes como candidatos contratados de uma vaga própria de integração."""
    from onboarding.models import CandidateStage, CandidateTask, OnboardingStage, OnboardingTask
    from recruitment.models import Candidate, Recruitment, Stage

    if not dados["onboarding"]:
        return
    pessoas = {p["id"]: p for p in dados["colaboradores"]}
    cargos = {ctx["cargo"][pessoas[o["colaborador"]]["cargo"]] for o in dados["onboarding"]}
    responsaveis = [ctx["emp"][o["responsavel"]] for o in dados["onboarding"] if o["responsavel"] in ctx["emp"]]
    inicio = min(date.fromisoformat(o["inicio"]) for o in dados["onboarding"])

    rec = Recruitment._base_manager.filter(title=ONB_TITULO).first()
    if rec is None:
        # Vaga por evento (várias posições), não publicada e sem vagas abertas: fica fora
        # dos cartões de vagas em andamento, mas aberta para aparecer no onboarding.
        rec = Recruitment(title=ONB_TITULO, is_event_based=True, is_published=False, vacancy=0,
                          company_id=ctx["empresa"], start_date=inicio,
                          description="Integração dos colaboradores admitidos nos últimos 60 dias. Dados fictícios.")
        rec.save()
        _data_criacao(rec, inicio)
        conta("vaga de integração")
    rec.open_positions.add(*cargos)
    rec.recruitment_managers.add(*responsaveis)
    contratado = Stage._base_manager.filter(recruitment_id=rec, stage_type="shortlisted").first()
    if contratado is None:
        Stage._base_manager.filter(recruitment_id=rec, stage_type="applied").update(stage="Inscrição")
        Stage._base_manager.filter(recruitment_id=rec, stage_type="initial").update(stage="Triagem")
        contratado = Stage(recruitment_id=rec, stage="Contratado", stage_type="shortlisted", sequence=5)
        contratado.save()

    # Etapas de onboarding: a primeira reaproveita a "Initial" criada pelo signal
    etapas = {}
    for seq, nome in enumerate(ONB_ETAPAS + [ONB_FINAL]):
        st = OnboardingStage._base_manager.filter(recruitment_id=rec, stage_title=nome).first()
        if st is None and seq == 0:
            st = OnboardingStage._base_manager.filter(recruitment_id=rec, stage_title="Initial").first()
            if st is not None:
                st.stage_title = nome
                st.save()
        if st is None:
            st = OnboardingStage(recruitment_id=rec, stage_title=nome, sequence=seq, is_final_stage=nome == ONB_FINAL)
            st.save()
            conta("etapas de onboarding")
        st.employee_id.add(*responsaveis)
        etapas[nome] = st

    tarefas = {}
    for o in dados["onboarding"]:
        for t in o["tarefas"]:
            chave = (t["etapa"], t["tarefa"])
            if chave in tarefas:
                continue
            ot = OnboardingTask._base_manager.filter(stage_id=etapas[t["etapa"]], task_title=t["tarefa"]).first()
            if ot is None:
                ot = OnboardingTask(stage_id=etapas[t["etapa"]], task_title=t["tarefa"])
                ot.save()
                conta("tarefas de onboarding (modelo)")
            tarefas[chave] = ot

    for o in dados["onboarding"]:
        p = pessoas[o["colaborador"]]
        cand = Candidate._base_manager.filter(email=p["email"], recruitment_id=rec).first()
        if cand is not None:
            continue
        ini = date.fromisoformat(o["inicio"])
        cand = Candidate(
            name=f"{p['nome']} {p['sobrenome']}"[:100], email=p["email"], mobile=p["telefone"][:15],
            gender=GENERO[p["genero"]], recruitment_id=rec, job_position_id=ctx["cargo"][p["cargo"]],
            stage_id=contratado, resume="recruitment/resume/curriculo-ficticio.pdf",
            joining_date=ini, hired_date=ini, start_onboard=True, source="software", country="Brazil",
        )
        cand.save()
        Candidate._base_manager.filter(pk=cand.pk).update(offer_letter_status="joined", created_at=_quando(ini))
        conta("pessoas em onboarding")
        resp = ctx["emp"].get(o["responsavel"])
        cs = CandidateStage(candidate_id=cand, onboarding_stage_id=etapas[o["etapa"]])
        cs.save()
        _data_criacao(cs, ini)
        for t in o["tarefas"]:
            ot = tarefas[(t["etapa"], t["tarefa"])]
            ot.candidates.add(cand)
            if resp is not None:
                ot.employee_id.add(resp)
            ct = CandidateTask(candidate_id=cand, stage_id=ot.stage_id, onboarding_task_id=ot,
                               status=ONB_STATUS[t["status"]])
            ct.save()
            _data_criacao(ct, ini)
            conta("tarefas de onboarding")


# ----------------------------------------------------------------- offboarding

def _offboarding(dados, ctx, hoje, conta):
    from employee.models import EmployeeWorkInformation
    from offboarding.models import (EmployeeTask, ExitReason, Offboarding, OffboardingEmployee,
                                    OffboardingGeneralSetting, OffboardingStage, OffboardingTask,
                                    ResignationLetter)

    empresa = ctx["empresa"]
    pessoas = {p["id"]: p for p in dados["colaboradores"]}

    off = Offboarding._base_manager.filter(title=OFF_TITULO).first()
    if off is None:
        off = Offboarding(title=OFF_TITULO, company_id=empresa,
                          description="Processo de desligamento (dados fictícios).")
        off.save()  # cria as etapas padrão do Horilla
        conta("processo de offboarding")
    etapas = {}
    for st in OffboardingStage._base_manager.filter(offboarding_id=off):
        if st.type in OFF_ETAPAS and st.title != OFF_ETAPAS[st.type]:
            st.title = OFF_ETAPAS[st.type]
            st.save()
        etapas[st.type] = st

    # Cartas de demissão só aparecem com o recurso ligado (Configurações > Offboarding)
    cfg = OffboardingGeneralSetting._base_manager.filter(company_id=empresa).first() or OffboardingGeneralSetting(company_id=empresa)
    if not cfg.resignation_request:
        cfg.resignation_request = True
        cfg.save()

    def carta(emp, deixa, criada, oe=None):
        if ResignationLetter._base_manager.filter(employee_id=emp).exists():
            return
        rl = ResignationLetter(employee_id=emp, title="Pedido de demissão", status="approved",
                               planned_to_leave_on=deixa, offboarding_employee_id=oe,
                               description="Carta de pedido de demissão (dado fictício).")
        rl.save()
        _data_criacao(rl, criada)
        conta("cartas de demissão")

    # Checklist: uma tarefa-modelo por etapa (OffboardingTask), com o gestor da pessoa como
    # responsável, e a tarefa de cada pessoa (EmployeeTask). bulk_create porque o save() da
    # EmployeeTask notifica via request.user, que não existe aqui (e a carga não manda aviso).
    modelos = {}

    def tarefas(o, oe, emp, ini):
        novas = []
        feitas = set(EmployeeTask._base_manager.filter(employee_id=oe).values_list("task_id__title", flat=True))
        for t in o.get("tarefas", []):
            etapa = etapas[OFF_ETAPA_GERADOR[t["etapa"]]]
            if t["titulo"] not in modelos:
                modelos[t["titulo"]], c = OffboardingTask._base_manager.get_or_create(
                    title=t["titulo"], stage_id=etapa, defaults={"is_required": True})
                if c:
                    conta("tarefas de offboarding (modelo)")
            gestor = emp.employee_work_info.reporting_manager_id
            if gestor:
                modelos[t["titulo"]].managers.add(gestor)
            if t["titulo"] not in feitas:
                novas.append(EmployeeTask(employee_id=oe, task_id=modelos[t["titulo"]],
                                          status=STATUS_TAREFA_OFF[t["status"]]))
        if novas:
            EmployeeTask._base_manager.bulk_create(novas)
            EmployeeTask._base_manager.filter(employee_id=oe).update(created_at=_quando(ini))
            conta("tarefas de offboarding", len(novas))

    no_processo = set()
    for o in dados["offboarding"]:
        no_processo.add(o["colaborador"])
        emp = ctx["emp"][o["colaborador"]]
        ini, fim = date.fromisoformat(o["aviso_inicio"]), date.fromisoformat(o["ultimo_dia"])
        oe = OffboardingEmployee._base_manager.filter(employee_id=emp).first()
        if oe is None:
            tipo = "archived" if o["concluido"] else OFF_ETAPA_GERADOR[o["etapa"]]
            oe = OffboardingEmployee(employee_id=emp, stage_id=etapas[tipo], notice_period=(fim - ini).days,
                                     unit="day", notice_period_starts=ini, notice_period_ends=fim)
            oe.save()
            _data_criacao(oe, ini)
            conta("desligamentos concluídos" if o["concluido"] else "desligamentos em andamento")
            es = o["entrevista_saida"]
            if es:
                titulo = es["motivo"] or TIPO_DESLIG[o["tipo"]]
                er = ExitReason(offboarding_employee_id=oe, title=titulo[:50], description=(
                    f"{TIPO_DESLIG[o['tipo']]}. Entrevista de saída: nota {es['nota_empresa']}/10 para a empresa; "
                    f"recomendaria a empresa: {'sim' if es['recomendaria'] else 'não'}."))
                er.save()
                _data_criacao(er, fim)
                conta("entrevistas de saída")
        if o["tipo"] == "pedido_demissao":
            carta(emp, fim, ini, oe)
        tarefas(o, oe, emp, ini)

    # Desligados fora do processo (mais antigos): fim do vínculo na ficha de trabalho,
    # que o Horilla usa para inativos; pedido de demissão também vira carta aprovada.
    for p in dados["colaboradores"]:
        if not p["desligamento"] or p.get("readmissao") or p["ativo"]:
            continue
        emp = ctx["emp"][p["id"]]
        fim = date.fromisoformat(p["desligamento"])
        # .update() e não save(): é só a data, e o núcleo regrava a ficha a cada carga
        n = EmployeeWorkInformation._base_manager.filter(employee_id=emp).exclude(contract_end_date=fim).update(contract_end_date=fim)
        conta("fim de vínculo na ficha", n)
        if p["id"] not in no_processo and p["motivo_desligamento"] == "pedido_demissao":
            # Mesmo aviso de 30 dias que o gerador usa no offboarding
            carta(emp, fim, fim - timedelta(days=30))


# ------------------------------------------------------- histórico de vínculo

def _historico_vinculo(dados, ctx, conta):
    """Promoções e mudanças de contrato no log de auditoria da ficha de trabalho.

    O Horilla não tem histórico de carreira; tem o simple_history da ficha
    (EmployeeWorkInformation), que a aba Histórico do perfil mostra. Grava uma versão
    por evento com a data do evento (_history_date) e data as versões criadas pela carga
    do núcleo na admissão, com cargo/salário/contrato de antes dos eventos.
    """
    from base.models import EmployeeType
    from employee.models import EmployeeWorkInformation

    H = EmployeeWorkInformation.history.model
    tipos = {t.employee_type: t for t in EmployeeType._base_manager.all()}
    pessoas = {p["id"]: p for p in dados["colaboradores"]}
    por_pessoa = {}
    for e in sorted(dados["eventos"], key=lambda e: e["data"]):
        if e["tipo"] in ("promocao", "mudanca_contrato"):
            por_pessoa.setdefault(e["colaborador"], []).append(e)

    for pid, eventos in por_pessoa.items():
        emp, p = ctx["emp"][pid], pessoas[pid]
        wi = EmployeeWorkInformation._base_manager.filter(employee_id=emp).first()
        if wi is None or H.objects.filter(id=wi.id, history_title__in=["Promoção", "Mudança contrato"]).exists():
            continue
        papel = lambda nome: ctx["papel"].get((p["cargo"], nome))
        atual = {"job_role_id": wi.job_role_id, "basic_salary": wi.basic_salary,
                 "salary_hour": wi.salary_hour, "employee_type_id": wi.employee_type_id}
        # Estado antes do primeiro evento, desfazendo os eventos do fim para o começo
        antes = dict(atual)
        for e in reversed(eventos):
            if e["tipo"] == "promocao":
                antes.update(job_role_id=papel(e["de"]), basic_salary=e["salario_anterior"],
                             salary_hour=round(e["salario_anterior"] / 220))
            else:
                antes.update(employee_type_id=tipos[e["de"]])
        # Versões já existentes (criadas pela carga do núcleo) passam a ser a admissão
        admissao = wi.date_joining or date.fromisoformat(p["admissao"])
        for i, h in enumerate(H.objects.filter(id=wi.id).order_by("history_date", "history_id")):
            campos = {"history_date": _quando(admissao, time(8, 0)) + timedelta(seconds=i)}
            if h.job_role_id_id:
                campos["job_role_id"] = antes["job_role_id"]
            if h.basic_salary:
                campos.update(basic_salary=antes["basic_salary"], salary_hour=antes["salary_hour"])
            if h.employee_type_id_id:
                campos["employee_type_id"] = antes["employee_type_id"]
            H.objects.filter(history_id=h.history_id).update(**campos)
        # Uma versão por evento, na data dele
        for k, v in antes.items():
            setattr(wi, k, v)
        for e in eventos:
            if e["tipo"] == "promocao":
                wi.job_role_id = papel(e["para"])
                wi.basic_salary, wi.salary_hour = e["salario_novo"], round(e["salario_novo"] / 220)
                titulo, texto = "Promoção", f"{e['de']} para {e['para']}; salário de {e['salario_anterior']} para {e['salario_novo']}."
            else:
                wi.employee_type_id = tipos[e["para"]]
                titulo, texto = "Mudança contrato", f"Contrato de {e['de']} para {e['para']}."
            wi._history_date = _quando(e["data"])
            wi.save()
            h = H.objects.filter(id=wi.id).order_by("-history_id").first()
            H.objects.filter(history_id=h.history_id).update(history_title=titulo, history_description=texto,
                                                            history_highlight=True)
            conta("promoções" if e["tipo"] == "promocao" else "mudanças de contrato")
        del wi._history_date
        # Volta ao estado atual do núcleo, se o último evento não bater com ele
        if any(getattr(wi, k) != v for k, v in atual.items()):
            for k, v in atual.items():
                setattr(wi, k, v)
            wi.save()
