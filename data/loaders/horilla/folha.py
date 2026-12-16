"""Folha de pagamento (payroll): moeda, proventos, descontos, IRRF, estruturas salariais,
empréstimos, reembolsos, ajustes, abono pecuniário e as rodadas de folha com os holerites.

Usa o ctx do núcleo (ctx["empresa"], ctx["emp"], ctx["cargo"]). Roda depois de
desempenho_ativos_chamados, que cria os contratos (payroll.Contract) que a folha lê.

As regras vêm da seção "folha" do gerador e são APROXIMADAS e FICTÍCIAS, sem valor legal.
Os valores de cada holerite não vêm do gerador: saem do cálculo do próprio Horilla
(payroll_calculation + save_payslip, dentro de uma rodada criada por create_batch, como o
assistente "Run payroll" faz).

Decisões (detalhes e lacunas no README):
- INSS progressivo: componente de fórmula (min/max por faixa) sobre salário + gratificação.
- IRRF: "filing status" do Horilla com faixas anuais (mensal x 12), dedução por dependente
  como dedução padrão (um filing status por número de filhos, até 3) e a isenção até
  R$ 5 mil como "rebate". A redução gradual entre R$ 5 mil e R$ 7.350 não cabe no modelo.
- FGTS e INSS patronal: parte da empresa (employer formula) nos descontos de FGTS e INSS.
- Os holerites não leem o resumo de ponto. O gerador só tem ponto dos últimos 60 dias e, no
  banco carregado, sábado e domingo contam como dia útil (não há folga semanal configurada),
  então a rodada desceria quase um terço do salário como falta. Cada holerite é calculado como
  na tela "Create Payslip" (sem resumo), que desconta só licença não remunerada.
- PJ não tem holerite. Pessoas desligadas também não: o Horilla só gera para quem está ativo,
  e os contratos delas estão encerrados.
- Reembolso.save() lê request.user: o carregador põe um request falso do admin nos
  _thread_locals só durante esses saves. Nenhum save desta etapa manda e-mail ou notificação
  (só as views mandam).
"""

import math
import re
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

STATUS_REEMBOLSO = {"pendente": "requested", "aprovado": "approved", "rejeitado": "rejected"}
STATUS_RODADA = {"rascunho": "draft", "em_revisao": "review", "aprovada": "approved", "paga": "paid"}
# Como batch_set_status: o holerite segue a etapa da rodada
STATUS_HOLERITE = {"draft": "draft", "review": "review_ongoing", "approved": "confirmed", "paid": "paid"}
TIPO_EMPRESTIMO = {"emprestimo": "loan", "adiantamento": "advanced_salary"}
TIPO_AJUSTE = {"diferenca": "arrears", "devolucao": "recovery"}
RE_TIPO_CONTRATO = re.compile(r"^Contrato (CLT|PJ|Estágio) –")
TITULO_ESTRUTURA = {"CLT": "CLT (aproximada, fictícia)", "Estágio": "Estágio (fictícia)"}
# Títulos em pt-BR dos componentes-padrão (payroll/system_components.py), pela system_key.
# O seed() do upstream nunca sobrescreve um título já gravado, então a tradução fica.
TITULO_SISTEMA = {
    "loan_payout": "Empréstimo",
    "loan_repayment": "Desconto de empréstimo",
    "advance_payout": "Adiantamento salarial",
    "advance_repayment": "Desconto de adiantamento salarial",
    "fine": "Multa",
    "penalty": "Desconto por ponto",
    "reimbursement": "Reembolso",
    "arrears": "Retroativo",
    "recovery": "Reposição",
    "leave_encashment": "Conversão de licença em dinheiro",
    "bonus_encashment": "Conversão de pontos de bônus",
}
NAO_TRIBUTAVEIS = ("loan_payout", "advance_payout", "reimbursement", "leave_encashment")
POS_IMPOSTO = ("loan_repayment", "advance_repayment")


def _d(s):
    return date.fromisoformat(s) if s else None


def _dt(d):
    return timezone.make_aware(datetime.combine(d, time(9, 0)))


def _codigo(id_regra):
    return id_regra.upper()


def _tipo_contrato(contrato, pessoa):
    """CLT, PJ ou Estágio. O contrato do Horilla não tem tipo: o carregador de contratos o pôs no nome."""
    m = RE_TIPO_CONTRATO.match(contrato.contract_name or "")
    return m.group(1) if m else pessoa["tipo_contrato"]


def _gc(model, defaults=None, **kw):
    obj = model._base_manager.filter(**kw).first()
    if obj:
        return obj, False
    obj = model(**kw, **(defaults or {}))
    obj.save()
    return obj, True


def _formula_progressiva(faixas, base):
    """Fórmula do Horilla (só + - * / min max) para uma tabela progressiva com teto."""
    partes, anterior = [], 0.0
    for f in faixas:
        aliq = f["aliquota"] / 100
        if anterior:
            partes.append(f"{aliq} * max(0, min({base}, {f['ate']}) - {anterior})")
        else:
            partes.append(f"{aliq} * min({base}, {f['ate']})")
        anterior = f["ate"]
    return " + ".join(partes)


def _imposto_progressivo(faixas, renda):
    total, anterior = 0.0, 0.0
    for f in faixas:
        teto = f["ate"] if f["ate"] is not None else renda
        if renda > anterior:
            total += (min(renda, teto) - anterior) * f["aliquota"] / 100
        anterior = teto
    return total


def _aplica(regra, p, ctx_cargos):
    a = regra.get("aplica_a", {})
    if "contratos" in a and p["tipo_contrato"] not in a["contratos"]:
        return False
    if "modalidades" in a and p["modalidade"] not in a["modalidades"]:
        return False
    if "cargos_nivel" in a and ctx_cargos[p["cargo"]]["nivel"] not in a["cargos_nivel"]:
        return False
    return True


def carregar(dados, ctx):
    from django.contrib.auth import get_user_model

    criados = {}

    def conta(k, c=True):
        criados[k] = criados.get(k, 0) + (1 if c else 0)

    fo = dados["folha"]
    pessoas = {p["id"]: p for p in dados["colaboradores"]}
    admin = get_user_model().objects.filter(is_superuser=True).order_by("id").first()
    ctx["admin_user"] = admin
    ctx["admin_emp"] = getattr(admin, "employee_get", None)

    with transaction.atomic():
        _configuracoes(fo, ctx, conta)
    with transaction.atomic():
        comp = _componentes(dados, fo, ctx, pessoas, conta)
    with transaction.atomic():
        _contratos(dados, fo, ctx, pessoas, comp, conta)
    with transaction.atomic():
        _emprestimos(fo, ctx, conta)
    with transaction.atomic():
        _reembolsos(fo, ctx, conta)
    with transaction.atomic():
        _ajustes(fo, ctx, conta)
    _rodadas(dados, fo, ctx, pessoas, conta)
    return criados


# ---------------------------------------------------------------- configurações
def _configuracoes(fo, ctx, conta):
    from payroll.models.models import EncashmentGeneralSettings, PayPeriodSettings
    from payroll.models.tax_models import PayrollSettings

    empresa = ctx["empresa"]
    posicao = "prefix" if fo["moeda"]["posicao"] == "prefixo" else "postfix"
    # Há duas linhas (a da empresa e a "sem empresa" que o Horilla cria na primeira página);
    # as telas leem a da empresa selecionada e caem na outra
    if not PayrollSettings._base_manager.filter(company_id=empresa).exists():
        PayrollSettings(company_id=empresa).save()
    for s in PayrollSettings._base_manager.all():
        if (s.currency_symbol, s.position) != (fo["moeda"]["simbolo"], posicao):
            s.currency_symbol, s.position = fo["moeda"]["simbolo"], posicao
            s.save()
            conta("moeda ajustada")

    # Componentes-padrão (modelos de empréstimo, reembolso, retroativo...) com título em pt-BR.
    # update() e não save(): o signal do save() realinha as linhas geradas, e aqui só muda o nome.
    from payroll import system_components
    from payroll.models.models import Allowance, Deduction

    system_components.seed()
    for model in (Allowance, Deduction):
        for chave, titulo in TITULO_SISTEMA.items():
            n = model.objects.entire().filter(is_system=True, system_key=chave).exclude(title=titulo).update(title=titulo)
            if n:
                conta("componentes-padrao traduzidos", n)
    # Empréstimo, adiantamento, reembolso de despesa e abono pecuniário não são renda tributável no
    # Brasil; o padrão do Horilla é tributável. Ajuste da tela "Standard pay items" (campo Taxable),
    # feito antes de criar empréstimos e reembolsos, que copiam a regra do modelo.
    for row in Allowance.objects.entire().filter(is_system=True, is_taxable=True, system_key__in=NAO_TRIBUTAVEIS):
        row.is_taxable = False
        row.save(update_fields=["is_taxable"])
        conta("componentes-padrao nao tributaveis")
    # A parcela do consignado e a do adiantamento não reduzem a base do IRRF (no Horilla são pré-imposto)
    for row in Deduction.objects.entire().filter(is_system=True, is_pretax=True, system_key__in=POS_IMPOSTO):
        row.is_pretax = False
        row.save(update_fields=["is_pretax"])
        conta("componentes-padrao pos-imposto")

    # Mês de calendário, pagamento no dia 5 do mês seguinte, sem geração automática
    pps, c = _gc(PayPeriodSettings, company_id=empresa, defaults={
        "boundary": PayPeriodSettings.CALENDAR_MONTH, "cycle_start_day": 1,
        "pay_day_of_month": fo["dia_pagamento"], "auto_generate": False})
    ctx["periodo_folha"] = pps
    conta("configuracao de periodo", c)

    # Abono pecuniário: o Horilla tem um valor por dia único para todos (lacuna). Usa a mediana
    # do valor esperado por dia dos pedidos do gerador.
    abonos = fo["abono_pecuniario"]
    por_dia = sorted(a["valor_esperado"] / a["dias"] for a in abonos) or [1]
    valor_dia = int(round(por_dia[len(por_dia) // 2]))
    if EncashmentGeneralSettings.objects.first() is None:
        EncashmentGeneralSettings(leave_amount=valor_dia, bonus_amount=1).save()
        conta("configuracao de abono")


# ---------------------------------------------------------------- componentes
def _componentes(dados, fo, ctx, pessoas, conta):
    from payroll.models.models import Allowance, Deduction, FilingStatus, SalaryStructure
    from payroll.models.tax_models import TaxBracket

    empresa = ctx["empresa"]
    cargos = {c["id"]: c for c in dados["cargos"]}
    ativos = [p for p in dados["colaboradores"] if p["ativo"]]
    comp = {}

    def componente(model, codigo, campos, chave):
        obj = model._base_manager.filter(code=codigo).first()
        novo = obj is None
        if novo:
            obj = model(code=codigo, company_id=empresa, **campos)
            obj.save()
        conta(chave, novo)
        return obj

    # Proventos
    for r in fo["proventos"]:
        campos = {"title": r["nome"], "is_taxable": r["tributavel"], "include_active_employees": False}
        if r["calculo"] == "fixo":
            campos.update(is_fixed=True, amount=r["valor"])
        else:
            campos.update(is_fixed=False, based_on="basic_pay", rate=r["percentual"])
        if "cargos_nivel" in r["aplica_a"]:
            campos["apply_by"] = "job_position"
        a = componente(Allowance, _codigo(r["id"]), campos, "proventos")
        comp[r["id"]] = a
        if "cargos_nivel" in r["aplica_a"]:
            # Por cargo, como a tela "Applies by: Job Position": quem entrar no cargo passa a receber
            a.apply_job_positions.add(*[ctx["cargo"][c["id"]] for c in dados["cargos"]
                                        if c["nivel"] in r["aplica_a"]["cargos_nivel"] and c["id"] in ctx["cargo"]])
        elif "modalidades" in r["aplica_a"]:
            # O Horilla não tem condição por modalidade: vai a lista de pessoas (fica parada no tempo)
            a.specific_employees.add(*[ctx["emp"][p["id"]] for p in ativos if _aplica(r, p, cargos)])

    plr = fo["plr"]
    a = componente(Allowance, "PLR", {
        "title": plr["nome"], "is_taxable": plr["tributavel"], "include_active_employees": False,
        "is_fixed": False, "based_on": "basic_pay", "rate": plr["percentual_salario"],
        "one_time_date": _d(plr["data"])}, "proventos")
    a.specific_employees.add(*[ctx["emp"][i] for i in plr["colaboradores"]])
    comp["plr"] = a

    # Descontos
    inss = next(r for r in fo["descontos"] if r["id"] == "inss")
    base = "(" + " + ".join("BASIC" if b == "salario" else _codigo(b) for b in inss["base"]) + ")"
    encargo = {e["id"]: e for e in fo["encargos_empresa"]}
    comp["inss"] = componente(Deduction, "INSS", {
        "title": "INSS", "is_pretax": True, "is_tax": False, "include_active_employees": False,
        "is_fixed": False, "based_on": "formula", "formula": _formula_progressiva(inss["faixas"], base),
        "employer_basis": Deduction.EMPLOYER_BASIS_FORMULA,
        "employer_formula": f"{base} * {encargo['inss_patronal']['percentual'] / 100}"}, "descontos")
    # FGTS não sai do salário: a linha do colaborador é zero e a parte da empresa vai como encargo
    comp["fgts"] = componente(Deduction, "FGTS", {
        "title": "FGTS (depósito da empresa)", "is_pretax": False, "is_tax": False,
        "include_active_employees": False, "is_fixed": False, "based_on": "formula", "formula": "0",
        "employer_basis": Deduction.EMPLOYER_BASIS_FORMULA,
        "employer_formula": f"{base} * {encargo['fgts']['percentual'] / 100}"}, "descontos")
    for r in fo["descontos"]:
        if r["id"] in ("inss", "irrf"):
            continue
        campos = {"title": r["nome"], "is_pretax": False, "is_tax": False, "include_active_employees": False}
        if r["calculo"] == "fixo":
            campos.update(is_fixed=True, amount=r["valor"])
        else:
            campos.update(is_fixed=False, based_on="basic_pay", rate=r["percentual"])
        if r.get("teto"):
            campos.update(has_max_limit=True, maximum_amount=r["teto"])
        d = componente(Deduction, _codigo(r["id"]), campos, "descontos")
        comp[r["id"]] = d
        if "modalidades" in r["aplica_a"]:
            d.specific_employees.add(*[ctx["emp"][p["id"]] for p in ativos if _aplica(r, p, cargos)])

    # IRRF: um filing status por número de dependentes (filhos, até 3)
    irrf = next(r for r in fo["descontos"] if r["id"] == "irrf")
    faixas_ano = [{"ate": f["ate"] * 12 if f["ate"] is not None else None, "aliquota": f["aliquota"]} for f in irrf["faixas"]]
    limite_isencao = irrf["isencao_ate"] * 12
    # O "rebate" perdoa até este valor de imposto anual quando a renda não passa do limite: o imposto
    # inteiro de quem ganha até o limite
    rebate = math.ceil(_imposto_progressivo(faixas_ano, limite_isencao))
    comp["irrf"] = {}
    for n in range(4):
        nome = f"IRRF – {n} dependente{'s' if n != 1 else ''} (aproximado)"
        fs, c = _gc(FilingStatus, filing_status=nome, defaults={
            "based_on": "taxable_gross_pay", "standard_deduction": round(irrf["deducao_por_dependente"] * 12 * n, 2),
            "rebate_income_limit": limite_isencao, "rebate_max_amount": rebate, "company_id": empresa,
            "description": "Tabela mensal x 12, isenção até R$ 5 mil/mês como rebate. Regra aproximada e fictícia."})
        conta("filing status (IRRF)", c)
        comp["irrf"][n] = fs
        anterior = 0.0
        for f in faixas_ano:
            _, c = _gc(TaxBracket, filing_status_id=fs, min_income=anterior,
                       defaults={"max_income": f["ate"], "tax_rate": f["aliquota"]})
            conta("faixas de IRRF", c)
            anterior = f["ate"] if f["ate"] is not None else anterior

    # Estruturas: o que vale para todos do tipo de contrato
    no_tipo = {
        "CLT": ([r["id"] for r in fo["proventos"] if r["aplica_a"] == {"contratos": ["CLT", "Estágio"]}],
                ["inss", "fgts"] + [r["id"] for r in fo["descontos"] if r.get("aplica_a") == {"contratos": ["CLT"]}
                                    and r["id"] not in ("inss", "irrf")]),
        "Estágio": ([r["id"] for r in fo["proventos"] if "Estágio" in r["aplica_a"].get("contratos", [])
                     and len(r["aplica_a"]) == 1], []),
    }
    comp["estrutura"] = {}
    for tipo, (provs, descs) in no_tipo.items():
        est, c = _gc(SalaryStructure, title=TITULO_ESTRUTURA[tipo], company_id=empresa,
                     defaults={"structure_mode": "gross_up"})
        conta("estruturas salariais", c)
        est.allowances.add(*[comp[i] for i in provs])
        est.deductions.add(*[comp[i] for i in descs])
        comp["estrutura"][tipo] = est
    return comp


# ---------------------------------------------------------------- contratos
def _contratos(dados, fo, ctx, pessoas, comp, conta):
    """Estrutura salarial e filing status nos contratos CLT e de estágio que a janela da folha alcança."""
    from django.db.models import Q

    from payroll.models.models import Contract

    ini = _d(fo["competencias"][0]["inicio"])
    for p in dados["colaboradores"]:
        if not p["ativo"]:
            continue
        e = ctx["emp"][p["id"]]
        contratos = Contract._base_manager.filter(employee_id=e, contract_status__in=("active", "expired")).filter(
            Q(contract_end_date__isnull=True) | Q(contract_end_date__gte=ini))
        for c in contratos:
            tipo = _tipo_contrato(c, p)
            if tipo not in comp["estrutura"]:
                continue
            est = comp["estrutura"][tipo]
            fs = comp["irrf"][min(p["filhos"], 3)] if tipo == "CLT" else None
            if c.salary_structure_id_id == est.pk and c.filing_status_id == getattr(fs, "pk", None):
                continue
            if c.contract_status == "active":
                # Como a tela do contrato: o save() põe a pessoa nos componentes da estrutura
                c.salary_structure_id, c.filing_status = est, fs
                c.save()
            else:
                # Contrato vencido na janela (promoção, mudança de contrato): o save() não muda nada nele
                # além do que se pede, mas também não sincroniza; o cálculo lê a estrutura do contrato
                Contract._base_manager.filter(pk=c.pk).update(salary_structure_id=est, filing_status=fs)
            conta("contratos com estrutura e IRRF")


# ---------------------------------------------------------------- empréstimos
def _emprestimos(fo, ctx, conta):
    from payroll.models.models import LoanAccount

    for r in fo["emprestimos"]:
        e = ctx["emp"][r["colaborador"]]
        if LoanAccount._base_manager.filter(employee_id=e, title=r["titulo"], provided_date=_d(r["concedido_em"])).exists():
            continue
        # O signal do Horilla cria o provento do valor emprestado (no mês da concessão) e uma
        # dedução por parcela, a partir da data da primeira
        la = LoanAccount(title=r["titulo"], employee_id=e, type=TIPO_EMPRESTIMO[r["tipo"]], loan_amount=r["valor"],
                         provided_date=_d(r["concedido_em"]), installments=r["parcelas"],
                         installment_amount=round(r["valor"] / r["parcelas"], 2),
                         installment_start_date=_d(r["primeira_parcela"]),
                         description="Empréstimo fictício, criado para testes do discovery.")
        la.save()
        LoanAccount._base_manager.filter(pk=la.pk).update(created_at=_dt(_d(r["concedido_em"])))
        conta("emprestimos" if r["tipo"] == "emprestimo" else "adiantamentos")


# ---------------------------------------------------------------- reembolsos e abono
class _RequestDoAdmin:
    """Reimbursement.save() lê request.user dos _thread_locals; põe o admin lá só durante o bloco."""

    def __init__(self, user):
        self.user = user

    def __enter__(self):
        from django.test import RequestFactory

        from horilla import horilla_middlewares

        self.tl = horilla_middlewares._thread_locals
        self.antes = getattr(self.tl, "request", None)
        req = RequestFactory().get("/")
        req.user = self.user
        self.tl.request = req
        return req

    def __exit__(self, *exc):
        self.tl.request = self.antes
        return False


def _reembolsos(fo, ctx, conta):
    from leave.models import LeaveType
    from payroll.models.models import Reimbursement

    with _RequestDoAdmin(ctx["admin_user"]):
        for r in fo["reembolsos"]:
            e, quando = ctx["emp"][r["colaborador"]], _d(r["data"])
            if Reimbursement._base_manager.filter(employee_id=e, title=r["titulo"], allowance_on=quando).exists():
                continue
            # Aprovado já no save(): o modelo cria o provento avulso (no mês de allowance_on), como o botão aprovar
            rb = Reimbursement(title=r["titulo"], type="reimbursement", employee_id=e, allowance_on=quando,
                               amount=r["valor"], status=STATUS_REEMBOLSO[r["status"]], description=r["descricao"])
            rb.save()
            Reimbursement._base_manager.filter(pk=rb.pk).update(created_at=_dt(quando))
            conta(f"reembolsos ({r['status']})")

        # Abono pecuniário = "leave encashment" do Horilla, sobre o tipo Férias. Só pedidos pendentes e
        # rejeitados: aprovar debitaria o saldo de férias do módulo de licenças.
        ferias = LeaveType._base_manager.filter(name="Férias").first()
        for r in fo["abono_pecuniario"]:
            e, quando = ctx["emp"][r["colaborador"]], _d(r["data"])
            titulo = f"Abono pecuniário ({r['dias']} dias de férias)"
            if Reimbursement._base_manager.filter(employee_id=e, title=titulo, allowance_on=quando).exists():
                continue
            rb = Reimbursement(title=titulo, type="leave_encashment", employee_id=e, allowance_on=quando,
                               leave_type_id=ferias, ad_to_encash=r["dias"], cfd_to_encash=0, status="requested",
                               description=f"Valor esperado pela regra do gerador: R$ {r['valor_esperado']:.2f}.")
            rb.save()  # o valor sai de dias x valor por dia das configurações
            if r["status"] == "rejeitado":
                rb.status = "rejected"
                rb.save()
            Reimbursement._base_manager.filter(pk=rb.pk).update(created_at=_dt(quando))
            conta(f"abono pecuniario ({r['status']})")


# ---------------------------------------------------------------- diferenças e devoluções
def _ajustes(fo, ctx, conta):
    from payroll.models.models import PayAdjustment

    for r in fo["ajustes"]:
        e, quando = ctx["emp"][r["colaborador"]], _d(r["data"])
        if PayAdjustment._base_manager.filter(employee_id=e, title=r["titulo"], pay_date=quando).exists():
            continue
        pa = PayAdjustment(employee_id=e, kind=TIPO_AJUSTE[r["tipo"]], title=r["titulo"], amount=r["valor"],
                           pay_date=quando, reason="Ajuste fictício, criado para testes do discovery.")
        pa.save()
        if r["tipo"] == "devolucao":
            # Confirmar cria o desconto do mês (recusa mês que já tem holerite)
            pa.approve(approved_by=ctx["admin_emp"])
        # Diferenças ficam em rascunho: com uma diferença confirmada, a lista "Arrears & Recovery"
        # quebra no SQLite (PayAdjustment.payslip() usa __contains em JSONField). Lacuna no README.
        PayAdjustment._base_manager.filter(pk=pa.pk).update(created_at=_dt(quando - timedelta(days=10)))
        conta("diferencas (rascunho)" if r["tipo"] == "diferenca" else "devolucoes (confirmadas)")


# ---------------------------------------------------------------- rodadas e holerites
def _rodadas(dados, fo, ctx, pessoas, conta):
    from employee.models import Employee
    from payroll.methods import batch_run
    from payroll.methods.component_catalog import use_catalog
    from payroll.methods.contract_periods import contracts_in_period
    from payroll.models.payroll_batch import PayrollBatch, PayrollBatchLine

    comps = {c["mes"]: (_d(c["inicio"]), _d(c["fim"])) for c in fo["competencias"]}
    por_pk = {e.pk: k for k, e in ctx["emp"].items()}

    def entrada(p):
        return _d(p.get("readmissao") or p["admissao"])

    for r in fo["rodadas"]:
        ini, fim = comps[r["competencia"]]
        lote = PayrollBatch._base_manager.filter(batch_name=r["nome"], period_start=ini, period_end=fim).first()
        if lote is None:
            alvo = []
            for p in dados["colaboradores"]:
                if not p["ativo"] or p["tipo_contrato"] == "PJ" and not _ja_foi_clt(p, dados):
                    continue
                if r["diretorias"] != "todas" and p["diretoria"] not in r["diretorias"]:
                    continue
                admitido_no_mes = ini <= entrada(p) <= fim
                if r.get("so_admitidos_no_mes") and not admitido_no_mes:
                    continue
                if r.get("sem_admitidos_no_mes") and admitido_no_mes:
                    continue
                alvo.append(ctx["emp"][p["id"]])
            # Mesmo filtro do assistente: ativo, com contrato no período e sem holerite que se sobreponha
            ok, _fora = batch_run.eligible_employees(Employee._base_manager.filter(pk__in=[e.pk for e in alvo]), ini, fim)
            ok = [e for e in ok if _fatias(e, pessoas[por_pk[e.pk]], ini, fim, contracts_in_period)]
            if not ok:
                continue
            lote = batch_run.create_batch(name=r["nome"], start_date=ini, end_date=fim, employees=ok,
                                          user=ctx["admin_user"], settings=ctx["periodo_folha"])
            # Na tela, a empresa vem da empresa selecionada no request
            PayrollBatch._base_manager.filter(pk=lote.pk).update(company_id=ctx["empresa"])
            conta("rodadas de folha")
        if lote.lines.filter(status=PayrollBatchLine.QUEUED).exists():
            with use_catalog():
                for linha in lote.lines.select_related("employee_id").filter(status=PayrollBatchLine.QUEUED):
                    e = linha.employee_id
                    _gerar_linha(lote, linha, e, pessoas[por_pk[e.pk]], contracts_in_period, conta)
            batch_run._finish(lote)
            lote.refresh_from_db()
            lote.payslips.update(created_at=_dt(fim + timedelta(days=1)))
            PayrollBatch._base_manager.filter(pk=lote.pk).update(created_at=_dt(fim + timedelta(days=1)))
        alvo_status = STATUS_RODADA[r["status"]]
        if lote.status != alvo_status:
            ok, motivo = lote.can_transition_to(alvo_status)
            if not ok:
                raise RuntimeError(f"Rodada {lote}: {motivo}")
            # Como batch_set_status: a rodada muda e os holerites seguem
            lote.status = alvo_status
            lote.save(update_fields=["status"])
            lote.payslips.update(status=STATUS_HOLERITE[alvo_status])
            conta(f"rodadas {r['status']}")


def _ja_foi_clt(p, dados):
    """Quem virou PJ dentro da janela ainda tem meses de CLT a pagar."""
    return any(e["colaborador"] == p["id"] and e["tipo"] == "mudanca_contrato" and e["de"] in ("CLT", "Estágio")
               for e in dados["eventos"])


def _fatias(e, p, ini, fim, contracts_in_period):
    """Os contratos do período que entram na folha (PJ fica de fora)."""
    return [(c, a, b) for c, a, b in contracts_in_period(e, ini, fim) if _tipo_contrato(c, p) != "PJ"]


def _gerar_linha(lote, linha, e, p, contracts_in_period, conta):
    """Um holerite por contrato no período, como batch_run._generate_one, mas sem o resumo de ponto."""
    from django.db import transaction as tx

    from payroll.methods.contract_periods import use_contract
    from payroll.methods.methods import payslip_fields, save_payslip
    from payroll.methods.payroll_run import StructureConfigurationError, payroll_calculation
    from payroll.methods.tax_calc import TaxComputationError
    from payroll.models.payroll_batch import PayrollBatchLine

    fatias = _fatias(e, p, lote.period_start, lote.period_end, contracts_in_period)
    try:
        with tx.atomic():
            holerite = None
            for contrato, ini, fim in fatias:
                with use_contract(contrato):
                    # month_summary vazio: o mesmo cálculo da tela "Create Payslip" (ver o docstring do módulo)
                    res = payroll_calculation(e, ini, fim, month_summary={}, prorate_slice=len(fatias) > 1)
                holerite = save_payslip(**payslip_fields(res, e, status="draft", group_name=lote.batch_name,
                                                         payroll_batch=lote))
                conta("holerites")
            if holerite is None:
                linha.status, linha.message = PayrollBatchLine.SKIPPED, "Sem contrato CLT ou de estágio no período"
            else:
                linha.status, linha.message, linha.payslip = PayrollBatchLine.DONE, "", holerite
            linha.save(update_fields=["status", "message", "payslip"])
    except (StructureConfigurationError, TaxComputationError) as exc:
        linha.status, linha.message = PayrollBatchLine.FAILED, str(exc)
        linha.save(update_fields=["status", "message"])
        conta("holerites com falha")
