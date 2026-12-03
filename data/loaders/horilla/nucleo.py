"""Núcleo: empresa, áreas, cargos, turnos, tipos, pessoas, vínculo, gestores, feriados e anúncios.

Preenche ctx para os outros módulos:
    ctx["empresa"]          -> base.Company
    ctx["emp"][id]          -> employee.Employee (id do gerador, ex. "C0001")
    ctx["dept"][area_id]    -> base.Department
    ctx["cargo"][cargo_id]  -> base.JobPosition
    ctx["turno"][nome]      -> base.EmployeeShift
"""

from datetime import date, datetime, time, timedelta

from django.db import transaction

GENERO = {"feminino": "female", "masculino": "male", "outro": "other"}
ESTADO_CIVIL = {"solteiro": "single", "casado": "married", "divorciado": "divorced"}
CORES_DIRETORIA = ["#2563eb", "#059669", "#7c3aed", "#db2777", "#d97706", "#0891b2"]
DIAS = ["monday", "tuesday", "wednesday", "thursday", "friday"]


def _gc(model, defaults=None, **kw):
    obj = model._base_manager.filter(**kw).first()
    if obj:
        return obj, False
    obj = model(**kw, **(defaults or {}))
    obj.save()
    return obj, True


def carregar(dados, ctx):
    from base.models import (Announcement, Company, Department, EmployeeShift, EmployeeShiftDay,
                             EmployeeShiftSchedule, EmployeeType, Holidays, JobPosition, JobRole, WorkType)
    from employee.models import Employee, EmployeeTag, EmployeeWorkInformation

    criados = {}
    conta = lambda k, c: criados.__setitem__(k, criados.get(k, 0) + (1 if c else 0))

    with transaction.atomic():
        emp_cfg = dados["empresa"]
        empresa = Company._base_manager.order_by("id").first()
        if empresa is None:
            empresa = Company(company=emp_cfg["nome"], hq=True)
        empresa.company = emp_cfg["nome"]
        empresa.country, empresa.state, empresa.city = "Brazil", "Sao Paulo", emp_cfg["cidade"]
        empresa.hq = True
        empresa.save()
        ctx["empresa"] = empresa

        def da_empresa(obj):
            if hasattr(obj, "company_id") and hasattr(obj.company_id, "add"):
                obj.company_id.add(empresa)

        tags = {}
        for i, d in enumerate(dados["diretorias"]):
            t, c = _gc(EmployeeTag, defaults={"color": CORES_DIRETORIA[i % len(CORES_DIRETORIA)]}, title=f"Diretoria de {d['nome']}")
            tags[d["id"]] = t
            conta("diretorias (tags)", c)

        ctx["dept"] = {}
        for a in dados["areas"]:
            d, c = _gc(Department, department=a["nome"])
            da_empresa(d)
            ctx["dept"][a["id"]] = d
            conta("areas", c)

        orcadas = {p["cargo"]: p["orcadas"] for p in dados["posicoes_orcadas"]}
        ctx["cargo"], ctx["papel"] = {}, {}
        for cg in dados["cargos"]:
            jp, c = _gc(JobPosition, defaults={"headcount": orcadas.get(cg["id"], 0)},
                        job_position=cg["nome"], department_id=ctx["dept"][cg["area"]])
            da_empresa(jp)
            ctx["cargo"][cg["id"]] = jp
            conta("cargos", c)
            nomes = [f"Analista {s}" for s in ("Júnior", "Pleno", "Sênior")] if cg["nivel"] == "analista" else [cg["nome"]]
            for n in nomes:
                jr, c = _gc(JobRole, job_role=n, job_position_id=jp)
                da_empresa(jr)
                ctx["papel"][(cg["id"], n)] = jr
                conta("funcoes", c)

        tipos_trab = {}
        for m in dados["modalidades"]:
            wt, c = _gc(WorkType, work_type=m)
            da_empresa(wt)
            tipos_trab[m] = wt
            conta("modalidades", c)
        tipos_emp = {}
        for t in dados["tipos_contrato"]:
            et, c = _gc(EmployeeType, employee_type=t)
            da_empresa(et)
            tipos_emp[t] = et
            conta("tipos de contrato", c)

        # Tolerância de 5 min na entrada (CLT, art. 58 §1º). Sem ela, todo minuto vira atraso.
        from attendance.models import GraceTime
        tolerancia, c = _gc(GraceTime, defaults={"allowed_time": "00:05:00", "allowed_clock_in": True, "allowed_clock_out": True},
                            is_default=True)
        if c:
            da_empresa(tolerancia)
        conta("tolerancia", c)

        ctx["turno"] = {}
        dias = {d.day: d for d in EmployeeShiftDay.objects.all()}
        for tn in dados["turnos"]:
            sh, c = _gc(EmployeeShift, defaults={"weekly_full_time": "40:00", "full_time": "176:00", "grace_time_id": tolerancia},
                        employee_shift=tn["nome"])
            da_empresa(sh)
            ctx["turno"][tn["nome"]] = sh
            conta("turnos", c)
            if c:
                sh.days.set([dias[d] for d in DIAS if d in dias])
                for d in DIAS:
                    if d in dias:
                        ini = datetime.strptime(tn["entrada"], "%H:%M").time()
                        fim = datetime.strptime(tn["saida"], "%H:%M").time()
                        # Um signal do Horilla já cria o horário quando os dias são definidos
                        s = EmployeeShiftSchedule._base_manager.filter(day=dias[d], shift_id=sh).first() or EmployeeShiftSchedule(day=dias[d], shift_id=sh)
                        # O Horilla conta a jornada de ponta a ponta, sem intervalo: o Comercial (9h às 18h)
                        # inclui 1 h de almoço; Manhã e Tarde têm 20 min de pausa.
                        s.start_time, s.end_time = ini, fim
                        s.minimum_working_hour = "09:00" if tn["nome"] == "Comercial" else "08:20"
                        s.save()
                        da_empresa(s)

        # Pessoas
        ctx["emp"] = {}
        for p in dados["colaboradores"]:
            e = Employee._base_manager.filter(email=p["email"]).first()
            novo = e is None
            if novo:
                e = Employee(email=p["email"])
            e.badge_id = p["id"]
            e.employee_first_name = p["nome"]
            e.employee_last_name = p["sobrenome"]
            e.phone = p["telefone"]
            e.address = p["endereco"][:200]
            e.country, e.state, e.city, e.zip = "Brazil", {"SP": "Sao Paulo", "RJ": "Rio de Janeiro", "MG": "Minas Gerais"}[p["uf"]], p["cidade"][:30], p["cep"]
            e.dob = date.fromisoformat(p["nascimento"])
            e.gender = GENERO[p["genero"]]
            e.marital_status = ESTADO_CIVIL[p["estado_civil"]]
            e.children = p["filhos"]
            e.qualification = p["escolaridade"][:50]
            ce = p["contato_emergencia"]
            e.emergency_contact = ce["telefone"][:15]
            e.emergency_contact_name = ce["nome"][:20]
            e.emergency_contact_relation = ce["relacao"][:20]
            e.save()
            # Desligados ficam inativos; o save() reativa só quando há request, que aqui não há
            if e.is_active != p["ativo"]:
                Employee._base_manager.filter(pk=e.pk).update(is_active=p["ativo"])
                e.is_active = p["ativo"]
            ctx["emp"][p["id"]] = e
            conta("colaboradores", novo)

        for p in dados["colaboradores"]:
            e = ctx["emp"][p["id"]]
            wi = EmployeeWorkInformation._base_manager.filter(employee_id=e).first() or EmployeeWorkInformation(employee_id=e)
            cg = next(c for c in dados["cargos"] if c["id"] == p["cargo"])
            wi.department_id = ctx["dept"][p["area"]]
            wi.job_position_id = ctx["cargo"][p["cargo"]]
            papel = f"Analista {p['senioridade']}" if cg["nivel"] == "analista" and p.get("senioridade") else cg["nome"]
            wi.job_role_id = ctx["papel"].get((p["cargo"], papel)) or ctx["papel"].get((p["cargo"], cg["nome"]))
            wi.reporting_manager_id = ctx["emp"].get(p["gestor"]) if p["gestor"] else None
            # Diretores e PJ não batem ponto: sem turno, o Horilla não os espera todo dia (senão viram "ausentes")
            sem_ponto = p["nivel"] == "diretor" or p["tipo_contrato"] == "PJ"
            wi.shift_id = None if sem_ponto else ctx["turno"][p["turno"]]
            wi.work_type_id = tipos_trab[p["modalidade"]]
            wi.employee_type_id = tipos_emp[p["tipo_contrato"]]
            wi.company_id = empresa
            wi.location = p["cidade"]
            wi.email = p["email"]
            wi.mobile = p["telefone"]
            wi.date_joining = date.fromisoformat(p.get("readmissao") or p["admissao"])
            if p["desligamento"] and not p.get("readmissao"):
                wi.contract_end_date = date.fromisoformat(p["desligamento"])
            elif p["tipo_contrato"] in ("Estágio", "PJ"):
                wi.contract_end_date = wi.date_joining + timedelta(days=730 if p["tipo_contrato"] == "Estágio" else 365)
                while wi.contract_end_date < date.fromisoformat(dados["meta"]["hoje"]):
                    wi.contract_end_date += timedelta(days=365)
            wi.basic_salary = p["salario"]
            wi.salary_hour = round(p["salario"] / 220)
            wi.save()
            wi.tags.set([tags[p["diretoria"]]])

        # Recarrega as pessoas: as instâncias acima guardam em cache o vínculo de antes do save()
        # (sem turno), e os outros módulos leem emp.employee_work_info
        por_pk = Employee._base_manager.select_related("employee_work_info").in_bulk([e.pk for e in ctx["emp"].values()])
        ctx["emp"] = {k: por_pk[e.pk] for k, e in ctx["emp"].items()}

        for f in dados["feriados"]:
            if f["abrangencia"] == "ponto facultativo":
                continue
            d = date.fromisoformat(f["data"])
            h, c = _gc(Holidays, defaults={"end_date": d, "company_id": empresa}, name=f["nome"], start_date=d)
            conta("feriados", c)

        hoje = date.fromisoformat(dados["meta"]["hoje"])
        for i, a in enumerate(dados["anuncios"]):
            an, c = _gc(Announcement, defaults={"description": a["texto"], "expire_date": hoje + timedelta(days=20 + 10 * i)}, title=a["titulo"])
            da_empresa(an)
            conta("anuncios", c)

    return criados
