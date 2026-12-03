"""Presença e licenças: tipos de licença, saldos, solicitações e marcações de ponto.

Recebe o ctx do núcleo (ctx["emp"][id] -> Employee). Ordem: licenças primeiro (o
Horilla tira os dias de licença aprovada do banco de horas), depois a presença.

Onde o Horilla calcula algo que os painéis leem, usamos o próprio fluxo dele:
- ponto: as funções de entrada/saída da tela (clock_in_out.py), que criam a
  atividade, a presença, o atraso, a saída antecipada, as horas trabalhadas, a
  hora extra, a validação automática, o registro diário (WorkRecords) e o banco
  de horas (AttendanceOverTime);
- validação e aprovação de hora extra: Attendance.save() e
  Attendance.approve_overtime_bulk(), como as telas de validar e aprovar;
- saldo: a mesma conta da tela de aprovar (desconta primeiro o saldo acumulado,
  depois o do período); cancelamento por request/decide_leave_cancellation.
O único bulk_create é o da atribuição de saldo, que é o mesmo que a tela de
atribuir em lote usa (AvailableLeave.pre_save_processing + bulk_create).

Idempotente: presença por (pessoa, data), falta por registro diário (pessoa,
data), tipo de licença pelo nome, saldo por (tipo, pessoa) e solicitação por
(pessoa, tipo, início, fim).
"""

import time
from collections import defaultdict
from datetime import date, datetime, timedelta

from django.db import transaction
from django.utils import timezone

DIAS_PARA_VALIDAR = 2  # dias úteis mais recentes que ficam na fila de validação, como numa operação real
HORA_EXTRA_MIN = 30  # minutos após o fim do turno para o gestor aprovar a hora extra

STATUS = {"aprovada": "approved", "pendente": "requested", "rejeitada": "rejected", "cancelada": "cancelled"}

# Quem tem direito a cada tipo (só ativos; PJ não é empregado e não tem licença)
CLT_EST = ("CLT", "Estágio")
REGRAS = {
    "ferias": lambda p, anos: p["tipo_contrato"] in CLT_EST and anos >= 1,  # estágio: recesso de 30 dias após 1 ano
    "medica": lambda p, anos: p["tipo_contrato"] in CLT_EST,
    "maternidade": lambda p, anos: p["tipo_contrato"] == "CLT",
    "paternidade": lambda p, anos: p["tipo_contrato"] == "CLT",
    "compensatoria": lambda p, anos: p["tipo_contrato"] == "CLT",
    "aniversario": lambda p, anos: p["tipo_contrato"] in CLT_EST,
    "nao_remunerada": lambda p, anos: p["tipo_contrato"] == "CLT",
}
# Condições nativas do tipo de licença no Horilla (avaliadas ao atribuir)
CONDICOES = {
    "maternidade": [("gender", "female"), ("employment_type", "CLT")],
    "paternidade": [("gender", "male"), ("employment_type", "CLT")],
    "compensatoria": [("employment_type", "CLT")],
    "nao_remunerada": [("employment_type", "CLT")],
}


def _soma(conta, chave, n=1):
    conta[chave] = conta.get(chave, 0) + n


def _aware(d, hhmm):
    return timezone.make_aware(datetime.combine(d, datetime.strptime(hhmm, "%H:%M").time()))


def carregar(dados, ctx):
    hoje = date.fromisoformat(dados["meta"]["hoje"])
    if date.today() != hoje:
        print(f"[presenca_licencas] aviso: data do servidor {date.today()} difere de meta.hoje {hoje}; os cartões de 'hoje' vão divergir")
    conta = {}
    _licencas(dados, ctx, hoje, conta)
    _presenca(dados, ctx, hoje, conta)
    return conta


# ---------------------------------------------------------------- licenças


def _licencas(dados, ctx, hoje, conta):
    from leave.methods import decide_leave_cancellation, request_leave_cancellation
    from leave.models import AvailableLeave, LeaveRequest, LeaverequestComment, LeaveType, LeaveTypeCondition
    from leave.services import evaluate_leave_type_conditions

    pessoas = {p["id"]: p for p in dados["colaboradores"]}
    gestor = lambda pid: ctx["emp"].get(pessoas[pid]["gestor"]) if pessoas[pid]["gestor"] else None

    with transaction.atomic():
        # Tipos de licença (a cor do gerador não tem campo no Horilla)
        tipos = {}
        for t in dados["tipos_licenca"]:
            lt = LeaveType._base_manager.filter(name=t["nome"]).first()
            novo = lt is None
            if novo:
                lt = LeaveType(
                    name=t["nome"],
                    payment="paid" if t["remunerada"] else "unpaid",
                    payment_type="paid" if t["remunerada"] else "unpaid",
                    count=t["dias_ano"],
                    period_in="day",
                    total_days=t["dias_ano"],
                    limit_leave=True,
                    reset=True,  # saldo anual que renova em 1º de janeiro
                    reset_based="yearly",
                    reset_month="1",
                    reset_day="1",
                    carryforward_type="no carryforward",
                    require_approval="yes",
                    require_attachment="yes" if t["anexo"] else "no",
                    exclude_company_leave="no",  # dias corridos, como férias e atestado na CLT
                    exclude_holiday="no",
                    company_id=ctx["empresa"],
                )
                lt.save()
                for tipo_c, valor in CONDICOES.get(t["id"], []):
                    c, _ = LeaveTypeCondition.objects.get_or_create(condition_type=tipo_c, value=valor)
                    lt.conditions.add(c)
            tipos[t["id"]] = lt
            _soma(conta, "tipos de licença", novo)

        # Saldos: quem tem direito pela regra e pelas condições do Horilla; quem tem
        # solicitação no gerador recebe o saldo mesmo fora da regra (o dado manda)
        com_pedido = {(s["colaborador"], s["tipo"]) for s in dados["licencas"]}
        ja = set(AvailableLeave._base_manager.values_list("leave_type_id", "employee_id"))
        inicio_ano = date(hoje.year, 1, 1)
        novos = []
        for p in dados["colaboradores"]:
            if not p["ativo"]:
                continue
            emp = ctx["emp"][p["id"]]
            entrada = date.fromisoformat(p.get("readmissao") or p["admissao"])
            anos = (hoje - entrada).days / 365.25
            for tid, regra in REGRAS.items():
                lt = tipos[tid]
                if (lt.id, emp.id) in ja:
                    continue
                elegivel = regra(p, anos) and evaluate_leave_type_conditions(lt, emp)[0]
                if not elegivel and (p["id"], tid) not in com_pedido:
                    continue
                if not elegivel:
                    _soma(conta, "saldos fora da regra (há pedido no gerador)")
                al = AvailableLeave(employee_id=emp, leave_type_id=lt, available_days=lt.total_days,
                                    assigned_date=max(inicio_ano, entrada))
                al.pre_save_processing()  # mesmo caminho da tela de atribuir em lote
                novos.append(al)
        AvailableLeave.objects.bulk_create(novos)
        _soma(conta, "saldos de licença", len(novos))

        # Solicitações, em ordem de início para o saldo descontar na sequência certa
        existentes = set(LeaveRequest._base_manager.values_list("employee_id", "leave_type_id", "start_date", "end_date"))
        for s in sorted(dados["licencas"], key=lambda s: (s["inicio"], s["id"])):
            emp, lt = ctx["emp"][s["colaborador"]], tipos[s["tipo"]]
            ini, fim = date.fromisoformat(s["inicio"]), date.fromisoformat(s["fim"])
            if (emp.id, lt.id, ini, fim) in existentes:
                continue
            pedida = date.fromisoformat(s["solicitada_em"])
            if pedida > hoje:
                _soma(conta, "pedidos com data de solicitação futura (ajustada para hoje)")
                pedida = hoje
            lr = LeaveRequest(employee_id=emp, leave_type_id=lt, start_date=ini, end_date=fim,
                              description=s["motivo"], status="requested", requested_date=pedida, created_by=emp)
            lr.save()
            alvo = STATUS[s["status"]]
            if alvo in ("approved", "cancelled") and not _aprovar(lr, AvailableLeave):
                _soma(conta, "aprovações recusadas por falta de saldo")
                alvo = "requested"
            if alvo == "rejected":
                # Como _reject_leave_request: motivo obrigatório e comentário do gestor
                lr.status, lr.leave_clashes_count = "rejected", 0
                lr.reject_reason = s.get("motivo_rejeicao") or "Motivo não informado na origem"
                lr.save()
                if gestor(s["colaborador"]):
                    LeaverequestComment.objects.create(request_id=lr, employee_id=gestor(s["colaborador"]), comment=lr.reject_reason)
            elif alvo == "cancelled":
                g = gestor(s["colaborador"]) or emp
                _, erro = request_leave_cancellation(lr.id, "Cancelamento pedido pelo colaborador", emp)
                if erro is None:
                    _, erro = decide_leave_cancellation(lr.id, True, g)
                if erro is not None:  # fora do fluxo (ex.: licença já terminada): estorna e cancela direto
                    al = AvailableLeave.objects.get(employee_id=emp, leave_type_id=lt)
                    al.available_days += lr.approved_available_days
                    al.carryforward_days += lr.approved_carryforward_days
                    al.save()
                    lr.refresh_from_db()
                    lr.status, lr.approved_available_days, lr.approved_carryforward_days = "cancelled", 0, 0
                    lr.save()
            _soma(conta, f"licenças ({s['status']})")


def _aprovar(lr, AvailableLeave):
    """Mesma conta de leave_request_approve: desconta o acumulado e depois o saldo do período."""
    al = AvailableLeave.objects.get(leave_type_id=lr.leave_type_id, employee_id=lr.employee_id)
    if al.available_days + al.carryforward_days < lr.requested_days:
        return False
    if lr.requested_days > al.carryforward_days:
        resto = lr.requested_days - al.carryforward_days
        lr.approved_carryforward_days = al.carryforward_days
        al.carryforward_days = 0
        al.available_days -= resto
        lr.approved_available_days = resto
    else:
        al.carryforward_days -= lr.requested_days
        lr.approved_carryforward_days = lr.requested_days
    lr.status = "approved"
    lr.save()
    al.save()
    return True


# ---------------------------------------------------------------- presença


def _presenca(dados, ctx, hoje, conta):
    from attendance.methods.utils import shift_schedule_today, strtime_seconds
    from attendance.models import Attendance, AttendanceOverTime, WorkRecords
    from attendance.views.clock_in_out import (clock_in_attendance_and_activity,
                                               clock_out_attendance_and_activity, early_out)
    from base.models import EmployeeShiftDay

    dias_semana = {d.day: d for d in EmployeeShiftDay.objects.all()}
    fim_turno = {t["nome"]: t["saida"] for t in dados["turnos"]}

    ja_ponto = set(Attendance._base_manager.values_list("employee_id", "attendance_date"))
    registros = defaultdict(list)
    for r in dados["presenca"]:
        registros[date.fromisoformat(r["data"])].append(r)

    t0 = time.time()
    for n, d in enumerate(sorted(registros), 1):
        if n % 10 == 0:
            print(f"[presenca_licencas] ponto: {n}/{len(registros)} dias ({time.time() - t0:.0f} s)", flush=True)
        dia = dias_semana[d.strftime("%A").lower()]
        # Atômico por dia: se cair no meio, o dia volta inteiro e a próxima carga refaz
        with transaction.atomic():
            for r in sorted(registros[d], key=lambda r: (r.get("entrada") or "", r["colaborador"])):
                emp = ctx["emp"][r["colaborador"]]
                turno = emp.employee_work_info.shift_id
                minimo, ini_s, fim_s = shift_schedule_today(day=dia, shift=turno)
                if r.get("falta"):
                    # Falta = dia sem marcação; no Horilla vira registro diário "Ausente"
                    wr = WorkRecords._base_manager.filter(employee_id=emp, date=d).first()
                    if wr and wr.work_record_type not in (None, "DFT"):
                        continue
                    wr = wr or WorkRecords(employee_id=emp, date=d)
                    wr.work_record_type, wr.message, wr.note = "ABS", "Falta", ""
                    wr.shift_id, wr.min_hour, wr.min_hour_second = turno, minimo, strtime_seconds(minimo)
                    wr.day_percentage = 0
                    wr.save()
                    _soma(conta, "faltas (registro diário ausente)")
                    continue
                if (emp.id, d) in ja_ponto:
                    continue
                # Entrada pelo mesmo caminho do botão da tela (cria atividade, presença e atraso)
                att = clock_in_attendance_and_activity(
                    employee=emp, date_today=d, attendance_date=d, day=dia, now=r["entrada"], shift=turno,
                    minimum_hour=minimo, start_time=ini_s, end_time=fim_s, in_datetime=_aware(d, r["entrada"]))
                _soma(conta, "presenças")
                if not r.get("saida"):
                    _soma(conta, "presenças de hoje só com entrada")
                    continue
                # Saída depois da meia-noite cai no dia seguinte
                d_saida = d + timedelta(days=1) if r["saida"] < r["entrada"] else d
                att = clock_out_attendance_and_activity(employee=emp, date_today=d_saida, now=r["saida"],
                                                        out_datetime=_aware(d_saida, r["saida"]))
                # A tela só marca saída antecipada se a saída foi no próprio dia
                if att and d_saida == d and not att.late_come_early_out.filter(type="early_out").exists():
                    early_out(attendance=att, start_time=ini_s, end_time=fim_s, shift=turno)

    # Gestor valida o que ficou fora da validação automática (mais de 9 h), exceto os últimos dias úteis
    dias_uteis = sorted(d for d in registros if d < hoje)
    corte = dias_uteis[-DIAS_PARA_VALIDAR] if len(dias_uteis) >= DIAS_PARA_VALIDAR else hoje
    meses = set()
    with transaction.atomic():
        for att in Attendance.objects.filter(attendance_validated=False, attendance_date__lt=corte,
                                             attendance_clock_out__isnull=False, is_validate_request=False):
            att.attendance_validated = True
            att.save()  # igual à tela de validar
            meses.add((att.employee_id_id, att.attendance_date.year, att.attendance_date.month))
            _soma(conta, "presenças validadas pelo gestor")
        # Validar não refaz o banco de horas do mês no save(); o próprio update_ot refaz
        for emp_id, ano, mes in sorted(meses):
            att = Attendance.objects.filter(employee_id_id=emp_id, attendance_date__year=ano, attendance_date__month=mes).first()
            ot = AttendanceOverTime.objects.filter(employee_id_id=emp_id, month=att.attendance_date.strftime("%B").lower(),
                                                   year=str(ano)).first()
            if ot:
                att.update_ot(ot)

        # Gestor aprova a hora extra de verdade (saída 30 min ou mais após o fim do turno) nos dias já validados
        aprovar = []
        for att in Attendance.objects.filter(attendance_validated=True, attendance_overtime_approve=False,
                                             overtime_second__gt=0, attendance_date__lt=corte).select_related("shift_id"):
            fim = fim_turno.get(att.shift_id.employee_shift if att.shift_id else None)
            if not fim or att.attendance_clock_out is None:
                continue
            saida = datetime.combine(att.attendance_clock_out_date or att.attendance_date, att.attendance_clock_out)
            limite = datetime.combine(att.attendance_date, datetime.strptime(fim, "%H:%M").time()) + timedelta(minutes=HORA_EXTRA_MIN)
            if saida >= limite:
                aprovar.append(att)
        Attendance.approve_overtime_bulk(aprovar)  # método do Horilla para a aprovação em lote
        _soma(conta, "horas extras aprovadas", len(aprovar))

    pendentes = Attendance.objects.filter(attendance_validated=False).count()
    conta["presenças a validar (fila)"] = pendentes
