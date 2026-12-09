"""Gerador de dados fictícios do peopleAnalyticsDiscovery (Fase 3).

Um único conjunto lógico para as duas ferramentas: os carregadores de cada uma
(data/loaders/<ferramenta>) leem data/out/dados.json e traduzem para o modelo dela.
Não lê nenhum arquivo externo. A mesma seed e a mesma data de referência geram
exatamente o mesmo arquivo.

Uso:
    python gerar.py [--seed 20261203] [--hoje 2026-12-03] [--colaboradores 250] [--saida ../out/dados.json]

Regras (SPEC, seção 7): nomes do Faker pt_BR, e-mails em @example.test, CPF
ausente ou inválido de propósito, salários em faixas inventadas, áreas com nomes
genéricos, datas relativas ao dia da carga e casos de borda de propósito.
"""

import argparse
import json
import os
import random
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from faker import Faker

VERSAO = 1

DIRETORIAS = {
    "Operações": ["Logística", "Atendimento ao Cliente", "Loja Centro", "Loja Shopping", "Qualidade"],
    "Comercial": ["Vendas Corporativas", "Vendas Online", "Parcerias", "Pós-venda"],
    "Tecnologia": ["Engenharia de Software", "Dados", "Infraestrutura", "Segurança da Informação", "Produto"],
    "Pessoas": ["Recrutamento e Seleção", "Desenvolvimento Humano", "Departamento Pessoal", "Remuneração e Benefícios"],
    "Financeiro": ["Contabilidade", "Controladoria", "Tesouraria", "Fiscal"],
    "Marketing": ["Marca", "Performance", "Conteúdo"],
}
# Peso de cada área no quadro (lojas, atendimento e logística são maiores)
PESO_AREA = defaultdict(lambda: 1.0, {
    "Logística": 3.0, "Atendimento ao Cliente": 3.0, "Loja Centro": 2.5, "Loja Shopping": 2.5,
    "Vendas Online": 1.6, "Engenharia de Software": 2.0, "Vendas Corporativas": 1.4,
})
OPERACIONAIS = {"Logística", "Atendimento ao Cliente", "Loja Centro", "Loja Shopping"}

NIVEIS = {
    # nível: (cargo, faixa salarial mensal inventada em R$)
    "diretor": ("Diretor(a)", (28000, 45000)),
    "coordenador": ("Coordenador(a)", (14000, 22000)),
    "especialista": ("Especialista", (10000, 16000)),
    "analista": ("Analista", (4500, 10000)),
    "assistente": ("Assistente", (2500, 4200)),
    "estagiario": ("Estagiário(a)", (1500, 2200)),
}
SENIORIDADE_ANALISTA = [("Júnior", 0.35), ("Pleno", 0.4), ("Sênior", 0.25)]

TURNOS = {
    "Comercial": ("09:00", "18:00"),
    "Manhã": ("06:00", "14:20"),
    "Tarde": ("13:40", "22:00"),
}
MODALIDADES = ["Presencial", "Híbrido", "Remoto"]

TIPOS_LICENCA = [
    # nome, dias por ano (alocação), remunerada, exige anexo
    {"id": "ferias", "nome": "Férias", "dias_ano": 30, "remunerada": True, "anexo": False, "cor": "#2563eb"},
    {"id": "medica", "nome": "Licença médica", "dias_ano": 15, "remunerada": True, "anexo": True, "cor": "#dc2626"},
    {"id": "maternidade", "nome": "Licença-maternidade", "dias_ano": 120, "remunerada": True, "anexo": True, "cor": "#db2777"},
    {"id": "paternidade", "nome": "Licença-paternidade", "dias_ano": 20, "remunerada": True, "anexo": True, "cor": "#7c3aed"},
    {"id": "compensatoria", "nome": "Folga compensatória", "dias_ano": 6, "remunerada": True, "anexo": False, "cor": "#059669"},
    {"id": "aniversario", "nome": "Folga de aniversário", "dias_ano": 1, "remunerada": True, "anexo": False, "cor": "#f59e0b"},
    {"id": "nao_remunerada", "nome": "Licença não remunerada", "dias_ano": 10, "remunerada": False, "anexo": False, "cor": "#6b7280"},
]

MOTIVOS_DESLIGAMENTO = [
    ("pedido_demissao", "Pedido de demissão", 0.45),
    ("sem_justa_causa", "Dispensa sem justa causa", 0.35),
    ("termino_contrato", "Término de contrato", 0.12),
    ("acordo", "Acordo entre as partes", 0.08),
]
MOTIVOS_SAIDA_ENTREVISTA = [
    "Proposta salarial melhor", "Falta de perspectiva de crescimento", "Mudança de cidade",
    "Relação com a liderança", "Carga de trabalho", "Mudança de carreira", "Questões pessoais",
]
MOTIVOS_REJEICAO_LICENCA = ["Período de fechamento do mês na área", "Equipe já tem outras pessoas ausentes no período",
                            "Saldo insuficiente", "Pedido com menos de 30 dias de antecedência"]
ETAPAS_RECRUTAMENTO = ["Inscrição", "Triagem", "Entrevista com RH", "Entrevista técnica", "Proposta", "Contratado"]
ORIGENS_CANDIDATO = ["LinkedIn", "Indicação", "Site de carreiras", "Portal de vagas", "Banco de talentos"]
MOTIVOS_REPROVACAO = ["Perfil técnico abaixo do esperado", "Pretensão salarial acima da faixa",
                      "Sem disponibilidade de horário", "Desistiu do processo", "Outro candidato aprovado"]
ETAPAS_ONBOARDING = [
    ("Documentação", ["Entregar documentos admissionais", "Assinar contrato de trabalho", "Cadastrar conta bancária"]),
    ("Equipamentos e acessos", ["Retirar notebook", "Criar e-mail e acessos", "Entregar crachá"]),
    ("Integração", ["Apresentação da empresa", "Treinamento de segurança da informação", "Conhecer a equipe"]),
    ("Acompanhamento", ["Conversa de 30 dias com o gestor", "Conversa de 45 dias com o gestor", "Avaliação de experiência"]),
]
ETAPAS_OFFBOARDING = [
    ("Aviso prévio", ["Registrar o aviso prévio", "Definir o último dia de trabalho"]),
    ("Devolução", ["Devolver notebook", "Devolver crachá", "Revogar acessos"]),
    ("Entrevista de saída", ["Agendar entrevista de saída", "Registrar motivos"]),
    ("Rescisão", ["Calcular verbas rescisórias", "Homologar rescisão"]),
]
CATEGORIAS_ATIVO = [
    ("Notebook", "NB", ["Notebook 14 pol. i5 16 GB", "Notebook 15 pol. i7 32 GB", "Notebook 13 pol. leve"]),
    ("Monitor", "MN", ["Monitor 24 pol.", "Monitor 27 pol."]),
    ("Celular corporativo", "CL", ["Smartphone intermediário", "Smartphone básico"]),
    ("Headset", "HS", ["Headset com fio", "Headset sem fio"]),
    ("Leitor de código de barras", "LC", ["Leitor de código de barras sem fio"]),
]
TIPOS_CHAMADO = [
    ("Folha e pagamentos", ["Desconto não identificado no holerite", "Dúvida sobre o adiantamento salarial",
                            "Hora extra não paga", "Informe de rendimentos"]),
    ("Benefícios", ["Inclusão de dependente no plano de saúde", "Cartão de vale-refeição bloqueado",
                    "Reembolso de auxílio home office", "Segunda via da carteirinha do plano odontológico"]),
    ("Férias e licenças", ["Saldo de férias divergente", "Como agendar férias fracionadas",
                           "Envio de atestado médico", "Licença-paternidade estendida"]),
    ("Acessos e equipamentos", ["Notebook lento", "Sem acesso ao sistema de ponto",
                                "Troca de headset", "Reset de senha do e-mail"]),
    ("Cadastro", ["Atualizar endereço", "Corrigir nome social", "Alterar conta bancária"]),
]
ANUNCIOS = [
    ("Campanha de vacinação contra a gripe", "A campanha acontece no refeitório da sede, das 9h às 16h, durante toda a semana. Traga um documento com foto."),
    ("Novo benefício: auxílio home office", "Quem trabalha no modelo híbrido ou remoto passa a receber o auxílio no próximo pagamento. Detalhes no portal de benefícios."),
    ("Ciclo de avaliação de desempenho aberto", "As autoavaliações ficam abertas até o fim do mês. Depois, cada gestor agenda a conversa de feedback com a equipe."),
    ("Horário especial de fim de ano", "Nos dias 24 e 31 de dezembro o expediente vai até as 14h nas áreas administrativas. As lojas seguem a escala do shopping."),
    ("Semana interna de prevenção de acidentes", "Palestras e treinamentos ao longo da semana. A programação completa está no mural de cada unidade."),
]
OBJETIVOS = {
    "default": [("Melhorar a satisfação dos clientes internos", ["Responder solicitações em até 2 dias", "Nota de satisfação acima de 8"]),
                ("Reduzir retrabalho nos processos da área", ["Mapear os 5 processos principais", "Reduzir erros em 20%"]),
                ("Desenvolver competências técnicas", ["Concluir 2 cursos internos", "Aplicar o aprendizado em um projeto"])],
    "Comercial": [("Aumentar a receita do trimestre", ["Atingir 100% da meta de vendas", "Fechar 10 novos clientes"])],
    "Operações": [("Melhorar o nível de serviço", ["Prazo de entrega no dia em 95% dos pedidos", "Reduzir avarias em 15%"])],
    "Tecnologia": [("Aumentar a estabilidade da plataforma", ["Disponibilidade de 99,9%", "Reduzir incidentes críticos pela metade"])],
    "Pessoas": [("Reduzir o turnover voluntário", ["Turnover voluntário abaixo de 2% ao mês", "Entrevista de saída em 100% dos casos"])],
    "Financeiro": [("Fechar o mês mais rápido", ["Fechamento contábil em até 5 dias úteis", "Zero ajustes depois do fechamento"])],
    "Marketing": [("Aumentar o tráfego qualificado", ["Crescer 15% as visitas orgânicas", "Reduzir o custo por aquisição em 10%"])],
}


def ascii_slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in s if c.isalnum() or c in ".-")


def pascoa(ano):
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    dia = ((h + l_ - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados(ano):
    p = pascoa(ano)
    lista = [
        (date(ano, 1, 1), "Confraternização Universal", "nacional"),
        (p - timedelta(days=48), "Carnaval (segunda-feira)", "ponto facultativo"),
        (p - timedelta(days=47), "Carnaval (terça-feira)", "ponto facultativo"),
        (p - timedelta(days=2), "Sexta-feira Santa", "nacional"),
        (date(ano, 4, 21), "Tiradentes", "nacional"),
        (date(ano, 5, 1), "Dia do Trabalho", "nacional"),
        (p + timedelta(days=60), "Corpus Christi", "ponto facultativo"),
        (date(ano, 7, 9), "Revolução Constitucionalista", "estadual (SP)"),
        (date(ano, 9, 7), "Independência do Brasil", "nacional"),
        (date(ano, 10, 12), "Nossa Senhora Aparecida", "nacional"),
        (date(ano, 11, 2), "Finados", "nacional"),
        (date(ano, 11, 15), "Proclamação da República", "nacional"),
        (date(ano, 11, 20), "Dia Nacional de Zumbi e da Consciência Negra", "nacional"),
        (date(ano, 12, 25), "Natal", "nacional"),
        (date(ano, 1, 25), "Aniversário da cidade de São Paulo", "municipal (São Paulo)"),
    ]
    return [{"data": d.isoformat(), "nome": n, "abrangencia": a} for d, n, a in sorted(lista)]


# Etapa do offboarding e tarefa (até 30 caracteres, limite do Horilla). Uma tarefa por etapa,
# na ordem em que o processo anda.
CHECKLIST_DESLIGAMENTO = [
    ("Aviso prévio", "Comunicar a equipe"),
    ("Devolução", "Devolver notebook e crachá"),
    ("Entrevista de saída", "Fazer a entrevista de saída"),
    ("Rescisão", "Homologar a rescisão"),
]

# Folha de pagamento (seção "folha"). Regras com sabor brasileiro, mas APROXIMADAS e FICTÍCIAS:
# servem só para dar números aos painéis, não têm valor legal e não seguem nenhuma convenção real.
# Os valores dos holerites não saem daqui: o carregador de cada ferramenta usa o cálculo dela.
FOLHA_COMPETENCIAS = 6  # meses fechados antes de --hoje
FOLHA_INSS_FAIXAS = [(1621.00, 7.5), (2902.84, 9.0), (4354.27, 12.0), (8475.55, 14.0)]  # aproximada; a última faixa é o teto
FOLHA_IRRF_FAIXAS = [(2428.80, 0.0), (2826.65, 7.5), (3751.05, 15.0), (4664.68, 22.5), (None, 27.5)]  # mensal, aproximada
FOLHA_IRRF_ISENCAO_ATE = 5000.00  # regra de 2026, simplificada: isento até este rendimento mensal
FOLHA_IRRF_DEDUCAO_DEPENDENTE = 189.59
FOLHA_PROVENTOS = [
    {"id": "vale_refeicao", "nome": "Vale-refeição", "calculo": "fixo", "valor": 880.0, "tributavel": False,
     "aplica_a": {"contratos": ["CLT", "Estágio"]}},
    {"id": "gratificacao_funcao", "nome": "Gratificação de função", "calculo": "percentual_salario", "percentual": 20.0,
     "tributavel": True, "base_inss": True, "aplica_a": {"contratos": ["CLT"], "cargos_nivel": ["coordenador", "diretor"]}},
    {"id": "home_office_remoto", "nome": "Auxílio home office (remoto)", "calculo": "fixo", "valor": 150.0, "tributavel": False,
     "aplica_a": {"contratos": ["CLT", "Estágio"], "modalidades": ["Remoto"]}},
    {"id": "home_office_hibrido", "nome": "Auxílio home office (híbrido)", "calculo": "fixo", "valor": 80.0, "tributavel": False,
     "aplica_a": {"contratos": ["CLT", "Estágio"], "modalidades": ["Híbrido"]}},
    {"id": "auxilio_transporte_estagio", "nome": "Auxílio-transporte (estágio)", "calculo": "fixo", "valor": 220.0,
     "tributavel": False, "aplica_a": {"contratos": ["Estágio"]}},
]
FOLHA_DESCONTOS_FIXOS = [
    {"id": "vale_transporte", "nome": "Vale-transporte", "calculo": "percentual_salario", "percentual": 6.0, "teto": 264.0,
     "aplica_a": {"contratos": ["CLT"], "modalidades": ["Presencial"]}},
    {"id": "plano_saude", "nome": "Plano de saúde (coparticipação)", "calculo": "fixo", "valor": 89.90,
     "aplica_a": {"contratos": ["CLT"]}},
]
TIPOS_REEMBOLSO = [
    ("Reembolso de quilometragem", 60, 420), ("Reembolso de despesa de viagem", 150, 1800),
    ("Reembolso de curso", 300, 1500), ("Reembolso de exame médico", 80, 350),
    ("Reembolso de material de escritório", 40, 260),
]


class Gerador:
    def __init__(self, seed, hoje, n_ativos):
        self.seed = seed
        self.rng = random.Random(seed)
        self.fk = Faker("pt_BR")
        self.fk.seed_instance(seed)
        self.hoje = hoje
        self.n = n_ativos
        self.emails = set()
        self.pessoas = []
        self.eventos = []
        self.bordas = []

    # ---------- utilidades ----------
    def escolha_pesada(self, pares):
        r, acc = self.rng.random(), 0.0
        for valor, peso in pares:
            acc += peso
            if r <= acc:
                return valor
        return pares[-1][0]

    def dia(self, inicio, fim):
        return inicio + timedelta(days=self.rng.randint(0, max(0, (fim - inicio).days)))

    def telefone(self, ddd=11):
        return f"({ddd}) 9{self.rng.randint(1000, 9999)}-{self.rng.randint(1000, 9999)}"

    def email(self, nome, sobrenome):
        base = f"{ascii_slug(nome.split()[0])}.{ascii_slug(sobrenome.split()[-1])}"
        e, i = f"{base}@example.test", 2
        while e in self.emails:
            e, i = f"{base}{i}@example.test", i + 1
        self.emails.add(e)
        return e

    def nome(self, genero):
        if genero == "feminino":
            primeiro = self.fk.first_name_female()
        elif genero == "masculino":
            primeiro = self.fk.first_name_male()
        else:
            primeiro = self.rng.choice(["Alex", "Ariel", "Darcy", "Jordan", "Kim", "Sam", "Noa", "Cris"])
        sobrenome = self.fk.last_name()
        if self.rng.random() < 0.5:
            sobrenome = f"{sobrenome} {self.fk.last_name()}"
        return primeiro, sobrenome

    def salario(self, nivel, senioridade=None):
        lo, hi = NIVEIS[nivel][1]
        if nivel == "analista" and senioridade:
            terco = (hi - lo) / 3
            idx = ["Júnior", "Pleno", "Sênior"].index(senioridade)
            lo, hi = lo + idx * terco, lo + (idx + 1) * terco
        return int(round(self.rng.uniform(lo, hi) / 50.0) * 50)

    # ---------- estrutura ----------
    def estrutura(self):
        self.diretorias = [{"id": f"D{i + 1}", "nome": d} for i, d in enumerate(DIRETORIAS)]
        self.areas = []
        for d in self.diretorias:
            for a in DIRETORIAS[d["nome"]]:
                self.areas.append({"id": f"A{len(self.areas) + 1:02d}", "nome": a, "diretoria": d["id"]})
        self.area_por_nome = {a["nome"]: a for a in self.areas}
        self.cargos = []
        for a in self.areas:
            for nivel in ["coordenador", "especialista", "analista", "assistente", "estagiario"]:
                self.cargos.append({"id": f"{a['id']}-{nivel}", "area": a["id"], "nivel": nivel, "nome": NIVEIS[nivel][0]})
        for d in self.diretorias:
            primeira = self.area_por_nome[DIRETORIAS[d["nome"]][0]]
            self.cargos.append({"id": f"{primeira['id']}-diretor", "area": primeira["id"], "nivel": "diretor", "nome": NIVEIS["diretor"][0]})

    def nova_pessoa(self, area, nivel, admissao, gestor=None, senioridade=None):
        genero = self.escolha_pesada([("feminino", 0.52), ("masculino", 0.47), ("outro", 0.01)])
        nome, sobrenome = self.nome(genero)
        diret = next(d["nome"] for d in self.diretorias if d["id"] == area["diretoria"])
        operacional = area["nome"] in OPERACIONAIS
        nasc = self.dia(self.hoje - timedelta(days=58 * 365), self.hoje - timedelta(days=19 * 365))
        if nivel == "estagiario":
            nasc = self.dia(self.hoje - timedelta(days=25 * 365), self.hoje - timedelta(days=18 * 365))
        if nivel == "estagiario":
            contrato = "Estágio"
        elif nivel in ("especialista", "diretor") and diret in ("Tecnologia", "Marketing") and self.rng.random() < 0.3:
            contrato = "PJ"
        else:
            contrato = "CLT"
        if operacional and nivel in ("assistente", "analista"):
            turno = self.rng.choice(["Manhã", "Tarde"]) if area["nome"] in ("Loja Centro", "Loja Shopping", "Logística") else "Comercial"
            modalidade = "Presencial"
        else:
            turno = "Comercial"
            modalidade = self.escolha_pesada([("Híbrido", 0.6), ("Presencial", 0.25), ("Remoto", 0.15)])
        uf, cidade = self.escolha_pesada([(("SP", "São Paulo"), 0.7), (("SP", "Guarulhos"), 0.08), (("SP", "Osasco"), 0.07),
                                          (("RJ", "Rio de Janeiro"), 0.08), (("MG", "Belo Horizonte"), 0.07)])
        p = {
            "id": f"C{len(self.pessoas) + 1:04d}",
            "nome": nome, "sobrenome": sobrenome, "genero": genero,
            "nascimento": nasc.isoformat(),
            "email": self.email(nome, sobrenome),
            "telefone": self.telefone(21 if uf == "RJ" else 31 if uf == "MG" else 11),
            "endereco": self.fk.street_address(), "cidade": cidade, "uf": uf,
            "cep": f"{self.rng.randint(1000, 9999)}{self.rng.randint(0, 9)}-{self.rng.randint(0, 999):03d}",
            "estado_civil": self.escolha_pesada([("solteiro", 0.45), ("casado", 0.45), ("divorciado", 0.10)]),
            "filhos": self.escolha_pesada([(0, 0.45), (1, 0.28), (2, 0.2), (3, 0.07)]),
            "escolaridade": self.escolha_pesada([("Ensino médio", 0.25), ("Superior incompleto", 0.15), ("Superior completo", 0.4),
                                                 ("Pós-graduação", 0.17), ("Mestrado", 0.03)]),
            "contato_emergencia": {"nome": self.fk.first_name(), "relacao": self.rng.choice(["Mãe", "Pai", "Cônjuge", "Irmã", "Irmão"]),
                                   "telefone": self.telefone()},
            # CPF ausente de propósito; alguns cadastros têm um CPF inválido, como numa planilha bagunçada
            "cpf": None if self.rng.random() < 0.9 else self.rng.choice(["111.111.111-11", "000.000.000-00", "123.456.789-00"]),
            "area": area["id"], "diretoria": area["diretoria"],
            "cargo": f"{area['id']}-{nivel}", "nivel": nivel, "senioridade": senioridade,
            "gestor": gestor, "admissao": admissao.isoformat(),
            "desligamento": None, "motivo_desligamento": None,
            "tipo_contrato": contrato, "salario": self.salario(nivel, senioridade),
            "turno": turno, "modalidade": modalidade, "ativo": True,
        }
        self.pessoas.append(p)
        self.eventos.append({"colaborador": p["id"], "tipo": "admissao", "data": p["admissao"]})
        return p

    def quadro(self):
        h = self.hoje
        antigo = lambda: self.dia(h - timedelta(days=12 * 365), h - timedelta(days=730))
        recente = lambda: self.dia(h - timedelta(days=729), h - timedelta(days=50))
        self.diretores = {}
        for d in self.diretorias:
            area = self.area_por_nome[DIRETORIAS[d["nome"]][0]]
            self.diretores[d["id"]] = self.nova_pessoa(area, "diretor", antigo())
        self.coordenadores = {}
        for a in self.areas:
            self.coordenadores[a["id"]] = self.nova_pessoa(a, "coordenador", antigo(), gestor=self.diretores[a["diretoria"]]["id"])
        restantes = self.n - len(self.pessoas)
        pesos = [PESO_AREA[a["nome"]] for a in self.areas]
        total = sum(pesos)
        cotas = [max(3, round(restantes * p / total)) for p in pesos]
        cotas[0] += restantes - sum(cotas)
        for a, cota in zip(self.areas, cotas):
            coord = self.coordenadores[a["id"]]["id"]
            for _ in range(cota):
                nivel = self.escolha_pesada([("analista", 0.5), ("assistente", 0.25), ("especialista", 0.13), ("estagiario", 0.12)])
                if a["nome"] in OPERACIONAIS:
                    nivel = self.escolha_pesada([("assistente", 0.6), ("analista", 0.3), ("especialista", 0.05), ("estagiario", 0.05)])
                sen = self.escolha_pesada(SENIORIDADE_ANALISTA) if nivel == "analista" else None
                adm = recente() if self.rng.random() < 0.3 else antigo()
                self.nova_pessoa(a, nivel, adm, gestor=coord, senioridade=sen)
        # Recém-admitidos com 20, 30 e 45 dias de casa (alertas do S01) e alguns de 1 a 15 dias
        for dias in [20, 30, 45, 3, 8, 12, 15, 1]:
            a = self.rng.choice([x for x in self.areas if x["nome"] not in ("Parcerias",)])
            nivel = self.rng.choice(["analista", "assistente"])
            self.nova_pessoa(a, nivel, h - timedelta(days=dias), gestor=self.coordenadores[a["id"]]["id"],
                             senioridade="Júnior" if nivel == "analista" else None)

    def historico(self):
        h = self.hoje
        ativos = [p for p in self.pessoas if p["nivel"] not in ("diretor", "coordenador")]
        # Desligados nos últimos 24 meses (pessoas que não estão mais no quadro)
        n_deslig = max(10, self.n // 6)
        for _ in range(n_deslig):
            a = self.rng.choice(self.areas)
            nivel = self.escolha_pesada([("analista", 0.45), ("assistente", 0.35), ("especialista", 0.1), ("estagiario", 0.1)])
            sen = self.escolha_pesada(SENIORIDADE_ANALISTA) if nivel == "analista" else None
            saida = self.dia(h - timedelta(days=720), h - timedelta(days=3))
            entrada = self.dia(saida - timedelta(days=6 * 365), saida - timedelta(days=60))
            p = self.nova_pessoa(a, nivel, entrada, gestor=self.coordenadores[a["id"]]["id"], senioridade=sen)
            mot = self.escolha_pesada([((m, d), w) for m, d, w in MOTIVOS_DESLIGAMENTO])
            if p["tipo_contrato"] == "Estágio":
                mot = ("termino_contrato", "Término de contrato")
            p.update(ativo=False, desligamento=saida.isoformat(), motivo_desligamento=mot[0],
                     motivo_saida=self.rng.choice(MOTIVOS_SAIDA_ENTREVISTA) if mot[0] == "pedido_demissao" else None)
            self.eventos.append({"colaborador": p["id"], "tipo": "desligamento", "data": p["desligamento"], "motivo": mot[1]})
        # Promoções
        for p in self.rng.sample([x for x in ativos if x["nivel"] == "analista" and x["senioridade"] != "Sênior"], 20):
            de = p["senioridade"]
            para = "Pleno" if de == "Júnior" else "Sênior"
            data = self.dia(max(date.fromisoformat(p["admissao"]) + timedelta(days=180), h - timedelta(days=700)), h - timedelta(days=10))
            if data >= h:
                continue
            novo = self.salario("analista", para)
            self.eventos.append({"colaborador": p["id"], "tipo": "promocao", "data": data.isoformat(),
                                 "de": f"Analista {de}", "para": f"Analista {para}", "salario_anterior": p["salario"], "salario_novo": max(novo, p["salario"])})
            p.update(senioridade=para, salario=max(novo, p["salario"]))
        # Mudanças de CLT para PJ
        candidatos = [x for x in ativos if x["tipo_contrato"] == "CLT" and x["nivel"] in ("especialista", "analista") and x["modalidade"] != "Presencial"]
        for p in self.rng.sample(candidatos, min(6, len(candidatos))):
            data = self.dia(max(h - timedelta(days=600), date.fromisoformat(p["admissao"]) + timedelta(days=120)), h - timedelta(days=20))
            self.eventos.append({"colaborador": p["id"], "tipo": "mudanca_contrato", "data": data.isoformat(), "de": "CLT", "para": "PJ"})
            p["tipo_contrato"] = "PJ"

    def bordas_de_proposito(self):
        h = self.hoje
        # 1. Especialista cadastrado como diretor
        esp = next(p for p in self.pessoas if p["ativo"] and p["nivel"] == "especialista")
        diretor_area = next(c for c in self.cargos if c["nivel"] == "diretor" and c["area"] == esp["area"]) if any(
            c["nivel"] == "diretor" and c["area"] == esp["area"] for c in self.cargos) else None
        esp["cargo"] = diretor_area["id"] if diretor_area else f"{esp['area']}-diretor"
        if not diretor_area:
            self.cargos.append({"id": esp["cargo"], "area": esp["area"], "nivel": "diretor", "nome": NIVEIS["diretor"][0]})
        self.bordas.append({"tipo": "especialista_como_diretor", "colaborador": esp["id"],
                            "descricao": "Cargo de Diretor(a) no cadastro, mas salário, nível e gestor de especialista."})
        # 2. Gestor sem equipe: a equipe de Parcerias responde ao coordenador de Vendas Corporativas
        parc = self.area_por_nome["Parcerias"]["id"]
        vc = self.coordenadores[self.area_por_nome["Vendas Corporativas"]["id"]]["id"]
        for p in self.pessoas:
            if p["area"] == parc and p["nivel"] != "coordenador":
                p["gestor"] = vc
        self.bordas.append({"tipo": "gestor_sem_equipe", "colaborador": self.coordenadores[parc]["id"],
                            "descricao": "Coordenador(a) de Parcerias sem ninguém respondendo a ele(a)."})
        # 3. Desligado que reaparece: readmitido com o mesmo e-mail
        desl = [p for p in self.pessoas if not p["ativo"] and p["motivo_desligamento"] in ("pedido_demissao", "termino_contrato")
                and date.fromisoformat(p["desligamento"]) < h - timedelta(days=200)]
        for p in desl[:3]:
            volta = self.dia(date.fromisoformat(p["desligamento"]) + timedelta(days=90), h - timedelta(days=30))
            self.eventos.append({"colaborador": p["id"], "tipo": "readmissao", "data": volta.isoformat()})
            p.update(ativo=True, readmissao=volta.isoformat())
            self.bordas.append({"tipo": "desligado_que_reaparece", "colaborador": p["id"],
                                "descricao": f"Desligado em {p['desligamento']} e readmitido em {volta.isoformat()}, mesmo cadastro."})
        # 4. Mesmo nome, pessoas diferentes
        a, b = self.rng.sample([p for p in self.pessoas if p["ativo"] and p["nivel"] in ("analista", "assistente")], 2)
        b["nome"], b["sobrenome"] = a["nome"], a["sobrenome"]
        b["email"] = self.email(a["nome"], a["sobrenome"])
        self.bordas.append({"tipo": "homonimos", "colaborador": [a["id"], b["id"]], "descricao": "Duas pessoas com o mesmo nome completo."})

    def posicoes_orcadas(self):
        ocup = Counter(p["cargo"] for p in self.pessoas if p["ativo"])
        lista = []
        for c in self.cargos:
            o = ocup.get(c["id"], 0)
            orc = o + self.escolha_pesada([(0, 0.6), (1, 0.25), (2, 0.1), (-1, 0.05)])
            lista.append({"cargo": c["id"], "orcadas": max(0, orc), "ocupadas": o})
        self.bordas.append({"tipo": "posicao_orcada_diferente", "descricao": "Cargos com mais ou menos posições orçadas do que ocupadas (ver posicoes_orcadas)."})
        return lista

    # ---------- módulos ----------
    def ativos_em(self, d):
        for p in self.pessoas:
            adm = date.fromisoformat(p.get("readmissao") or p["admissao"])
            if adm > d:
                continue
            if p["desligamento"] and not p.get("readmissao") and date.fromisoformat(p["desligamento"]) < d:
                continue
            yield p

    def licencas(self, feriados_set):
        h = self.hoje
        sols = []
        ativos = [p for p in self.pessoas if p["ativo"]]
        def dias_uteis(ini, n):
            d, out = ini, []
            while len(out) < n:
                if d.weekday() < 5 and d.isoformat() not in feriados_set:
                    out.append(d)
                d += timedelta(days=1)
            return out
        for p in ativos:
            adm = date.fromisoformat(p.get("readmissao") or p["admissao"])
            if p["tipo_contrato"] != "CLT":
                continue
            # Férias: quem tem mais de 1 ano tira ou agenda férias
            if (h - adm).days > 400 and self.rng.random() < 0.75:
                ini = self.dia(h - timedelta(days=330), h + timedelta(days=90))
                dur = self.rng.choice([10, 15, 20, 30])
                status = "aprovada" if ini < h else self.escolha_pesada([("aprovada", 0.55), ("pendente", 0.4), ("rejeitada", 0.05)])
                sols.append({"tipo": "ferias", "colaborador": p["id"], "inicio": ini.isoformat(),
                             "fim": (ini + timedelta(days=dur - 1)).isoformat(), "status": status,
                             "motivo": "Férias", "solicitada_em": (ini - timedelta(days=self.rng.randint(20, 60))).isoformat()})
            if self.rng.random() < 0.35:
                ini = self.dia(h - timedelta(days=300), h + timedelta(days=5))
                dur = self.rng.choice([1, 1, 2, 3, 5])
                sols.append({"tipo": "medica", "colaborador": p["id"], "inicio": ini.isoformat(),
                             "fim": (ini + timedelta(days=dur - 1)).isoformat(),
                             "status": "aprovada" if ini < h - timedelta(days=3) else "pendente",
                             "motivo": "Atestado médico", "solicitada_em": ini.isoformat()})
            if self.rng.random() < 0.15:
                ini = self.dia(h - timedelta(days=200), h + timedelta(days=30))
                sols.append({"tipo": "compensatoria", "colaborador": p["id"], "inicio": ini.isoformat(), "fim": ini.isoformat(),
                             "status": self.escolha_pesada([("aprovada", 0.6), ("pendente", 0.3), ("rejeitada", 0.1)]),
                             "motivo": "Compensação de horas do inventário", "solicitada_em": (ini - timedelta(days=7)).isoformat()})
            nasc = date.fromisoformat(p["nascimento"])
            aniv = nasc.replace(year=h.year) if not (nasc.month == 2 and nasc.day == 29) else date(h.year, 3, 1)
            if abs((aniv - h).days) < 120 and self.rng.random() < 0.5:
                sols.append({"tipo": "aniversario", "colaborador": p["id"], "inicio": aniv.isoformat(), "fim": aniv.isoformat(),
                             "status": "aprovada" if aniv < h else "pendente", "motivo": "Folga de aniversário",
                             "solicitada_em": (aniv - timedelta(days=10)).isoformat()})
        # Licenças-maternidade e paternidade em andamento
        fem = [p for p in ativos if p["genero"] == "feminino" and p["tipo_contrato"] == "CLT" and p["nivel"] != "estagiario"]
        masc = [p for p in ativos if p["genero"] == "masculino" and p["tipo_contrato"] == "CLT" and p["nivel"] != "estagiario"]
        for p in self.rng.sample(fem, min(4, len(fem))):
            ini = self.dia(h - timedelta(days=100), h - timedelta(days=5))
            sols.append({"tipo": "maternidade", "colaborador": p["id"], "inicio": ini.isoformat(),
                         "fim": (ini + timedelta(days=119)).isoformat(), "status": "aprovada", "motivo": "Licença-maternidade",
                         "solicitada_em": (ini - timedelta(days=15)).isoformat()})
        for p in self.rng.sample(masc, min(3, len(masc))):
            ini = self.dia(h - timedelta(days=60), h + timedelta(days=20))
            sols.append({"tipo": "paternidade", "colaborador": p["id"], "inicio": ini.isoformat(),
                         "fim": (ini + timedelta(days=19)).isoformat(), "status": "aprovada" if ini < h else "pendente",
                         "motivo": "Nascimento de filho", "solicitada_em": (ini - timedelta(days=2)).isoformat()})
        for p in self.rng.sample(ativos, 4):
            ini = self.dia(h - timedelta(days=150), h + timedelta(days=60))
            sols.append({"tipo": "nao_remunerada", "colaborador": p["id"], "inicio": ini.isoformat(),
                         "fim": (ini + timedelta(days=self.rng.randint(2, 7))).isoformat(),
                         "status": self.escolha_pesada([("aprovada", 0.4), ("pendente", 0.3), ("rejeitada", 0.3)]),
                         "motivo": "Assunto pessoal", "solicitada_em": (ini - timedelta(days=10)).isoformat()})
        # Sem sobreposição por pessoa (o formulário do Horilla recusaria); a mais longa fica
        ocupado, finais = defaultdict(set), []
        for s in sorted(sols, key=lambda x: -((date.fromisoformat(x["fim"]) - date.fromisoformat(x["inicio"])).days)):
            ini, fim = date.fromisoformat(s["inicio"]), date.fromisoformat(s["fim"])
            dias = {(ini + timedelta(days=k)).isoformat() for k in range((fim - ini).days + 1)}
            if dias & ocupado[s["colaborador"]]:
                continue
            ocupado[s["colaborador"]] |= dias
            finais.append(s)
        sols = sorted(finais, key=lambda x: (x["inicio"], x["colaborador"]))
        for i, s in enumerate(sols):
            s["id"] = f"L{i + 1:05d}"
            s["solicitada_em"] = min(date.fromisoformat(s["solicitada_em"]), h).isoformat()
            if s["status"] == "aprovada" and date.fromisoformat(s["inicio"]) > h and self.rng.random() < 0.05:
                s["status"] = "cancelada"
            s["motivo_rejeicao"] = self.rng.choice(MOTIVOS_REJEICAO_LICENCA) if s["status"] == "rejeitada" else None
        return sols

    def presenca(self, feriados_set, licencas, dias=60):
        h = self.hoje
        ausente = defaultdict(set)
        for s in licencas:
            if s["status"] != "aprovada":
                continue
            d = date.fromisoformat(s["inicio"])
            while d <= date.fromisoformat(s["fim"]):
                ausente[s["colaborador"]].add(d.isoformat())
                d += timedelta(days=1)
        regs = []
        for off in range(dias, -1, -1):
            d = h - timedelta(days=off)
            if d.weekday() >= 5 or d.isoformat() in feriados_set:
                continue
            for p in self.ativos_em(d):
                if p["nivel"] == "diretor" or p["tipo_contrato"] == "PJ":
                    continue  # diretores e PJ não batem ponto
                if d.isoformat() in ausente[p["id"]]:
                    continue
                if self.rng.random() < 0.03:
                    regs.append({"colaborador": p["id"], "data": d.isoformat(), "falta": True})
                    continue
                ini_s, fim_s = TURNOS[p["turno"]]
                ini = datetime.combine(d, datetime.strptime(ini_s, "%H:%M").time())
                fim = datetime.combine(d, datetime.strptime(fim_s, "%H:%M").time())
                atraso = self.rng.gauss(-4, 6)
                if self.rng.random() < 0.08:
                    atraso = self.rng.uniform(10, 50)
                saida = self.rng.gauss(4, 8)
                if self.rng.random() < 0.05:
                    saida = -self.rng.uniform(20, 90)
                elif self.rng.random() < 0.10:
                    saida = self.rng.uniform(40, 150)  # hora extra
                ent = ini + timedelta(minutes=round(atraso))
                sai = fim + timedelta(minutes=round(saida))
                r = {"colaborador": p["id"], "data": d.isoformat(), "entrada": ent.strftime("%H:%M"), "saida": sai.strftime("%H:%M")}
                if d == h:
                    # Hoje: só a entrada, e só para parte do quadro (cartão "Entradas hoje")
                    if self.rng.random() > 0.7:
                        continue
                    r["saida"] = None
                regs.append(r)
        return regs

    def recrutamento(self):
        h = self.hoje
        vagas, cands = [], []
        abertas = self.rng.sample(self.areas, 10)
        fechadas = self.rng.sample(self.areas, 6)
        for i, (a, aberta) in enumerate([(x, True) for x in abertas] + [(x, False) for x in fechadas]):
            nivel = self.rng.choice(["analista", "analista", "assistente", "especialista"])
            ini = self.dia(h - timedelta(days=150), h - timedelta(days=10)) if aberta else self.dia(h - timedelta(days=330), h - timedelta(days=160))
            v = {"id": f"V{i + 1:03d}", "titulo": f"{NIVEIS[nivel][0]} de {a['nome']}", "area": a["id"], "cargo": f"{a['id']}-{nivel}",
                 "abertura": ini.isoformat(), "fechamento": None if aberta else (ini + timedelta(days=self.rng.randint(30, 80))).isoformat(),
                 "status": "aberta" if aberta else "fechada", "quantidade": self.rng.choice([1, 1, 1, 2, 3]),
                 "codigo_externo": f"REQ-{ini.year}-{self.rng.randint(100, 999)}",
                 "gestor": self.coordenadores[a["id"]]["id"], "etapas": ETAPAS_RECRUTAMENTO,
                 "descricao": f"Buscamos {NIVEIS[nivel][0].lower()} para a área de {a['nome']}. Vaga fictícia, criada para testes."}
            vagas.append(v)
            n = self.rng.randint(6, 16)
            for _ in range(n):
                genero = self.escolha_pesada([("feminino", 0.5), ("masculino", 0.49), ("outro", 0.01)])
                nome, sob = self.nome(genero)
                cand_em = self.dia(ini, min(h, ini + timedelta(days=60)))
                if aberta:
                    etapa = self.escolha_pesada([(e, w) for e, w in zip(ETAPAS_RECRUTAMENTO, [0.25, 0.25, 0.2, 0.15, 0.1, 0.05])])
                else:
                    etapa = self.escolha_pesada([("Contratado", 0.15), ("Triagem", 0.45), ("Entrevista com RH", 0.25), ("Entrevista técnica", 0.15)])
                reprovado = etapa != "Contratado" and (not aberta or self.rng.random() < 0.2)
                c = {"id": f"K{len(cands) + 1:04d}", "vaga": v["id"], "nome": nome, "sobrenome": sob, "genero": genero,
                     "email": self.email(nome, sob), "telefone": self.telefone(), "origem": self.rng.choice(ORIGENS_CANDIDATO),
                     "candidatura": cand_em.isoformat(), "etapa": etapa,
                     "status": "contratado" if etapa == "Contratado" else ("reprovado" if reprovado else "em_andamento"),
                     "motivo_reprovacao": self.rng.choice(MOTIVOS_REPROVACAO) if reprovado else None,
                     "pretensao": self.salario(nivel, "Pleno" if nivel == "analista" else None),
                     "entrevistas": []}
                if etapa in ("Entrevista com RH", "Entrevista técnica", "Proposta", "Contratado"):
                    d = cand_em + timedelta(days=self.rng.randint(3, 15))
                    c["entrevistas"].append({"data": d.isoformat(), "hora": self.rng.choice(["09:30", "11:00", "14:00", "16:30"]),
                                             "entrevistador": v["gestor"]})
                if aberta and not reprovado and etapa in ("Triagem", "Entrevista com RH") and self.rng.random() < 0.3:
                    d = self.dia(h + timedelta(days=1), h + timedelta(days=12))
                    c["entrevistas"].append({"data": d.isoformat(), "hora": self.rng.choice(["10:00", "15:00"]), "entrevistador": v["gestor"]})
                cands.append(c)
        # Código de vaga externo duplicado de propósito
        vagas[3]["codigo_externo"] = vagas[1]["codigo_externo"]
        self.bordas.append({"tipo": "codigo_vaga_duplicado", "vagas": [vagas[1]["id"], vagas[3]["id"]],
                            "descricao": "Duas vagas com o mesmo código no sistema de recrutamento externo."})
        return vagas, cands

    def onboarding(self):
        h = self.hoje
        lista = []
        for p in self.pessoas:
            adm = date.fromisoformat(p["admissao"])
            if p["ativo"] and 0 <= (h - adm).days <= 60:
                dias = (h - adm).days
                tarefas = []
                for etapa, ts in ETAPAS_ONBOARDING:
                    for t in ts:
                        prazo = {"Documentação": 0, "Equipamentos e acessos": 1, "Integração": 5, "Acompanhamento": 30}[etapa]
                        if "45" in t or "experiência" in t:
                            prazo = 45
                        feito = dias > prazo + self.rng.randint(0, 5)
                        tarefas.append({"etapa": etapa, "tarefa": t, "status": "concluida" if feito else ("em_andamento" if dias >= prazo else "pendente"),
                                        "prazo": (adm + timedelta(days=prazo)).isoformat()})
                etapa_atual = next((t["etapa"] for t in tarefas if t["status"] != "concluida"), "Acompanhamento")
                lista.append({"colaborador": p["id"], "inicio": p["admissao"], "etapa": etapa_atual, "responsavel": p["gestor"], "tarefas": tarefas})
        return lista

    def offboarding(self):
        h = self.hoje
        lista = []
        for p in self.pessoas:
            if p["desligamento"] and not p.get("readmissao") and date.fromisoformat(p["desligamento"]) > h - timedelta(days=180):
                lista.append({"colaborador": p["id"], "tipo": p["motivo_desligamento"], "aviso_inicio": (date.fromisoformat(p["desligamento"]) - timedelta(days=30)).isoformat(),
                              "ultimo_dia": p["desligamento"], "etapa": "Rescisão", "concluido": True,
                              "entrevista_saida": {"motivo": p.get("motivo_saida"), "nota_empresa": self.rng.randint(4, 9), "recomendaria": self.rng.random() < 0.6}})
        # Desligamentos em andamento (aviso prévio correndo)
        cand = [p for p in self.pessoas if p["ativo"] and p["nivel"] in ("analista", "assistente") and not p.get("readmissao")]
        for p in self.rng.sample(cand, 5):
            ini = self.dia(h - timedelta(days=20), h - timedelta(days=1))
            tipo = self.escolha_pesada([("pedido_demissao", 0.7), ("sem_justa_causa", 0.3)])
            lista.append({"colaborador": p["id"], "tipo": tipo, "aviso_inicio": ini.isoformat(),
                          "ultimo_dia": (ini + timedelta(days=30)).isoformat(),
                          "etapa": self.rng.choice(["Aviso prévio", "Devolução", "Entrevista de saída"]), "concluido": False,
                          "entrevista_saida": None})
        # Checklist de desligamento: concluído = tudo feito; em andamento = etapas anteriores feitas,
        # a atual em curso (uma travada, para o painel ter o caso) e as seguintes a fazer.
        ordem = [e for e, _ in CHECKLIST_DESLIGAMENTO]
        em_curso = 0
        for o in lista:
            atual = len(ordem) if o["concluido"] else ordem.index(o["etapa"])
            if not o["concluido"]:
                em_curso += 1
            tarefas = []
            for etapa, titulo in CHECKLIST_DESLIGAMENTO:
                i = ordem.index(etapa)
                if i < atual:
                    st = "Concluída"
                elif i == atual:
                    st = "Travada" if em_curso == 2 else "Em andamento"
                else:
                    st = "A fazer"
                tarefas.append({"etapa": etapa, "titulo": titulo, "status": st})
            o["tarefas"] = tarefas
        return lista

    def desempenho(self):
        h = self.hoje
        sem = 1 if h.month <= 6 else 2
        ini = date(h.year, 1 if sem == 1 else 7, 1)
        fim = date(h.year, 6, 30) if sem == 1 else date(h.year, 12, 31)
        periodo = {"nome": f"{h.year} - {sem}º semestre", "inicio": ini.isoformat(), "fim": fim.isoformat()}
        objs, fbs = [], []
        diret_nome = {d["id"]: d["nome"] for d in self.diretorias}
        for p in self.pessoas:
            if not p["ativo"] or p["nivel"] == "estagiario":
                continue
            base = OBJETIVOS.get(diret_nome[p["diretoria"]], []) + OBJETIVOS["default"]
            for titulo, krs in self.rng.sample(base, self.rng.randint(1, 2)):
                alvo = self.rng.randint(0, 100)
                rks = [{"titulo": k, "progresso": min(100, max(0, alvo + self.rng.randint(-20, 20)))} for k in krs]
                progresso = round(sum(r["progresso"] for r in rks) / len(rks))
                objs.append({"colaborador": p["id"], "titulo": titulo, "periodo": periodo["nome"],
                             "status": "Concluído" if progresso == 100 else self.escolha_pesada([("No prazo", 0.55), ("Em risco", 0.25), ("Atrasado", 0.2)]),
                             "progresso": progresso, "resultados_chave": rks})
        gestores = [p for p in self.pessoas if p["ativo"] and p["nivel"] == "coordenador"]
        for g in gestores:
            equipe = [p for p in self.pessoas if p["ativo"] and p["gestor"] == g["id"]]
            for p in self.rng.sample(equipe, min(3, len(equipe))):
                fbs.append({"colaborador": p["id"], "gestor": g["id"], "periodo": periodo["nome"],
                            "titulo": f"Feedback do {periodo['nome']}",
                            "status": self.escolha_pesada([("Concluído", 0.5), ("Em andamento", 0.35), ("Não iniciado", 0.15)])})
        return periodo, objs, fbs

    def ativos_patrimonio(self):
        h = self.hoje
        itens = []
        ativos = [p for p in self.pessoas if p["ativo"]]
        for cat, pref, modelos in CATEGORIAS_ATIVO:
            if cat == "Notebook":
                alvo = [p for p in ativos if p["area"] not in [self.area_por_nome[x]["id"] for x in ("Loja Centro", "Loja Shopping")]]
            elif cat == "Leitor de código de barras":
                alvo = [p for p in ativos if self.area_por_nome["Logística"]["id"] == p["area"]]
            elif cat == "Celular corporativo":
                alvo = [p for p in ativos if p["nivel"] in ("diretor", "coordenador")]
            else:
                alvo = self.rng.sample(ativos, len(ativos) // 3)
            for p in alvo:
                itens.append({"id": f"{pref}{len(itens) + 1:05d}", "categoria": cat, "modelo": self.rng.choice(modelos),
                              "serie": f"{pref}-{self.rng.randint(10**7, 10**8 - 1)}", "compra": self.dia(h - timedelta(days=1400), h - timedelta(days=30)).isoformat(),
                              "valor": {"Notebook": 6500, "Monitor": 1200, "Celular corporativo": 2200, "Headset": 350, "Leitor de código de barras": 900}[cat],
                              "status": "Em uso", "com": p["id"], "desde": max(date.fromisoformat(p.get("readmissao") or p["admissao"]), h - timedelta(days=1000)).isoformat()})
            for _ in range(max(3, len(alvo) // 10)):
                itens.append({"id": f"{pref}{len(itens) + 1:05d}", "categoria": cat, "modelo": self.rng.choice(modelos),
                              "serie": f"{pref}-{self.rng.randint(10**7, 10**8 - 1)}", "compra": self.dia(h - timedelta(days=900), h - timedelta(days=10)).isoformat(),
                              "valor": {"Notebook": 6500, "Monitor": 1200, "Celular corporativo": 2200, "Headset": 350, "Leitor de código de barras": 900}[cat], "status": self.escolha_pesada([("Disponível", 0.7), ("Em manutenção", 0.3)]), "com": None, "desde": None})
        return itens

    def chamados(self):
        h = self.hoje
        lista = []
        ativos = [p for p in self.pessoas if p["ativo"]]
        rh = [p for p in ativos if p["area"] in [self.area_por_nome[x]["id"] for x in ("Departamento Pessoal", "Remuneração e Benefícios")]]
        for i in range(90):
            tipo, titulos = self.rng.choice(TIPOS_CHAMADO)
            aberto = self.dia(h - timedelta(days=30), h) if self.rng.random() < 0.45 else self.dia(h - timedelta(days=150), h - timedelta(days=31))
            idade = (h - aberto).days
            status = self.escolha_pesada([("Novo", 0.4), ("Em andamento", 0.4), ("Aguardando", 0.2)]) if idade < 7 else \
                self.escolha_pesada([("Resolvido", 0.6), ("Fechado", 0.25), ("Em andamento", 0.1), ("Cancelado", 0.05)])
            lista.append({"id": f"T{i + 1:04d}", "tipo": tipo, "titulo": self.rng.choice(titulos), "aberto_em": aberto.isoformat(),
                          "solicitante": self.rng.choice(ativos)["id"], "responsavel": self.rng.choice(rh)["id"] if rh else None,
                          "prioridade": self.escolha_pesada([("Baixa", 0.4), ("Média", 0.4), ("Alta", 0.2)]), "status": status,
                          "prazo": (aberto + timedelta(days=self.rng.choice([2, 3, 5, 10]))).isoformat(),
                          "resolvido_em": min(h, aberto + timedelta(days=self.rng.choice([0, 1, 1, 2, 3, 5, 8, 12]))).isoformat()
                          if status in ("Resolvido", "Fechado") else None,
                          "descricao": "Chamado fictício, criado para testes do discovery."})
        return lista

    def folha(self):
        """Regras e eventos da folha, aproximados e fictícios (sem valor legal).

        Usa um RNG próprio, derivado da seed, e não toca em self.rng nem no Faker: assim esta
        seção não muda nenhuma outra do arquivo. Só define regras e eventos; os valores de cada
        holerite saem do cálculo da própria ferramenta, no carregador.
        """
        rng = random.Random(f"{self.seed}-folha")
        h = self.hoje

        def pesada(pares):
            r, acc = rng.random(), 0.0
            for valor, peso in pares:
                acc += peso
                if r <= acc:
                    return valor
            return pares[-1][0]

        def dia(ini, fim):
            return ini + timedelta(days=rng.randint(0, max(0, (fim - ini).days)))

        def mes_seguinte(d, dia_do_mes=10):
            return date(d.year + (d.month == 12), d.month % 12 + 1, dia_do_mes)

        def entrada(p):
            return date.fromisoformat(p.get("readmissao") or p["admissao"])

        # Competências: os meses fechados antes de --hoje, do mais antigo ao mais recente
        comps, ano, mes = [], h.year, h.month
        for _ in range(FOLHA_COMPETENCIAS):
            ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
            ini = date(ano, mes, 1)
            comps.insert(0, {"mes": f"{ano}-{mes:02d}", "inicio": ini.isoformat(),
                             "fim": (mes_seguinte(ini, 1) - timedelta(days=1)).isoformat()})
        ini_janela, fim_janela = date.fromisoformat(comps[0]["inicio"]), date.fromisoformat(comps[-1]["fim"])
        ini_ultimo = date.fromisoformat(comps[-1]["inicio"])

        # Quem tem holerite: ativos CLT ou estágio. PJ fica fora da folha (emite nota fiscal).
        na_folha = [p for p in self.pessoas if p["ativo"] and p["tipo_contrato"] in ("CLT", "Estágio")]
        clt_antigos = [p for p in na_folha if p["tipo_contrato"] == "CLT" and entrada(p) <= ini_janela - timedelta(days=60)]

        inss_base = ["salario", "gratificacao_funcao"]
        descontos = [
            {"id": "inss", "nome": "INSS", "calculo": "progressivo", "base": inss_base, "reduz_base_irrf": True,
             "faixas": [{"ate": t, "aliquota": a} for t, a in FOLHA_INSS_FAIXAS], "aplica_a": {"contratos": ["CLT"]}},
            {"id": "irrf", "nome": "IRRF", "calculo": "tabela_progressiva_mensal",
             "faixas": [{"ate": t, "aliquota": a} for t, a in FOLHA_IRRF_FAIXAS],
             "isencao_ate": FOLHA_IRRF_ISENCAO_ATE, "deducao_por_dependente": FOLHA_IRRF_DEDUCAO_DEPENDENTE,
             "dependentes": "filhos", "aplica_a": {"contratos": ["CLT"]}},
        ] + FOLHA_DESCONTOS_FIXOS
        encargos = [
            {"id": "fgts", "nome": "FGTS", "percentual": 8.0, "base": inss_base, "aplica_a": {"contratos": ["CLT"]}},
            {"id": "inss_patronal", "nome": "INSS patronal", "percentual": 20.0, "base": inss_base, "aplica_a": {"contratos": ["CLT"]}},
        ]

        # PLR: uma parcela, em percentual do salário, para CLT admitidos antes do ano corrente
        mes_plr = date.fromisoformat(comps[2]["inicio"])
        plr = {"nome": "PLR (1ª parcela)", "data": mes_plr.replace(day=20).isoformat(), "percentual_salario": 60.0,
               "tributavel": False, "colaboradores": [p["id"] for p in na_folha
                                                      if p["tipo_contrato"] == "CLT" and entrada(p) < date(h.year, 1, 1)]}

        # Empréstimos consignados (10) e adiantamentos salariais (5)
        emprestimos = []
        for i, p in enumerate(rng.sample(clt_antigos, 15)):
            sal = p["salario"]
            if i < 10:
                # 4 concedidos no último mês fechado, para o painel do mês ter o que mostrar
                conc = dia(ini_ultimo, fim_janela - timedelta(days=5)) if i < 4 else dia(ini_janela, ini_ultimo - timedelta(days=1))
                valor = round(sal * rng.uniform(0.8, 3.0) / 50) * 50
                parcelas = rng.choice([6, 10, 12, 18, 24])
                parcelas = max(parcelas, -(-valor // (sal * 0.3)))  # parcela de no máximo 30% do salário
                tipo, titulo = "emprestimo", "Empréstimo consignado"
            else:
                conc = dia(ini_janela, fim_janela).replace(day=20)
                valor, parcelas = round(sal * 0.4 / 50) * 50, 1
                tipo, titulo = "adiantamento", "Adiantamento salarial"
            emprestimos.append({"id": f"E{i + 1:03d}", "colaborador": p["id"], "tipo": tipo, "titulo": titulo,
                                "valor": float(valor), "parcelas": int(parcelas), "concedido_em": conc.isoformat(),
                                "primeira_parcela": mes_seguinte(conc).isoformat()})

        # Reembolsos: 12 nas últimas semanas (a maioria pendente) e 28 ao longo do semestre
        reembolsos = []
        for i in range(40):
            p = rng.choice(na_folha)
            titulo, lo, hi = rng.choice(TIPOS_REEMBOLSO)
            d = dia(h - timedelta(days=30), h - timedelta(days=1)) if i < 12 else dia(ini_janela, h - timedelta(days=31))
            d = max(d, entrada(p))
            if (h - d).days <= 20:
                status = pesada([("pendente", 0.7), ("aprovado", 0.2), ("rejeitado", 0.1)])
            else:
                status = pesada([("aprovado", 0.8), ("rejeitado", 0.2)])
            reembolsos.append({"id": f"R{i + 1:03d}", "colaborador": p["id"], "titulo": titulo, "data": d.isoformat(),
                               "valor": round(rng.uniform(lo, hi), 2), "status": status,
                               "descricao": "Reembolso fictício, criado para testes do discovery."})

        # Diferenças a pagar (7) e devoluções a descontar (3), cada uma num mês da janela
        ajustes = []
        for i, p in enumerate(rng.sample(clt_antigos, 10)):
            comp = date.fromisoformat(rng.choice(comps)["inicio"])
            if i < 7:
                tipo, titulo, valor = "diferenca", rng.choice(["Diferença de horas extras do mês anterior",
                                                               "Diferença salarial retroativa", "Diferença de comissão"]), rng.uniform(150, 900)
            else:
                tipo, titulo, valor = "devolucao", rng.choice(["Devolução de pagamento a maior",
                                                               "Devolução de adiantamento de viagem"]), rng.uniform(100, 400)
            ajustes.append({"id": f"J{i + 1:03d}", "colaborador": p["id"], "tipo": tipo, "titulo": titulo,
                            "valor": round(valor, 2), "data": comp.replace(day=25).isoformat()})

        # Abono pecuniário (venda de 10 dias de férias): pedidos do último mês, ainda não aprovados
        abonos = []
        for i, p in enumerate(rng.sample([x for x in clt_antigos if entrada(x) <= h - timedelta(days=400)], 6)):
            abonos.append({"id": f"A{i + 1:03d}", "colaborador": p["id"], "dias": 10,
                           "data": dia(ini_ultimo, fim_janela).isoformat(), "status": "pendente" if i < 4 else "rejeitado",
                           "valor_esperado": round(p["salario"] / 30 * 10 * 4 / 3, 2)})

        # Rodadas: uma por mês, paga; o último mês ficou dividido em grupos, em etapas diferentes
        dir_id = {d["nome"]: d["id"] for d in self.diretorias}
        rodadas = []
        for c in comps[:-1]:
            nome = f"Folha {c['mes'][5:]}/{c['mes'][:4]}"
            rodadas.append({"competencia": c["mes"], "nome": nome, "diretorias": "todas", "status": "paga"})
        ult = f"{comps[-1]['mes'][5:]}/{comps[-1]['mes'][:4]}"
        for nomes, status in [(["Operações", "Comercial"], "paga"), (["Pessoas", "Financeiro"], "paga"),
                              (["Tecnologia"], "aprovada"), (["Marketing"], "em_revisao")]:
            rodadas.append({"competencia": comps[-1]["mes"], "nome": f"Folha {ult} – {' e '.join(nomes)}",
                            "diretorias": [dir_id[n] for n in nomes], "status": status, "sem_admitidos_no_mes": True})
        rodadas.append({"competencia": comps[-1]["mes"], "nome": f"Folha {ult} – admitidos no mês", "diretorias": "todas",
                        "status": "rascunho", "so_admitidos_no_mes": True})

        return {
            "aviso": "Regras aproximadas e fictícias, só para teste. Não têm valor legal.",
            "moeda": {"simbolo": "R$", "posicao": "prefixo"},
            "dia_pagamento": 5,
            "competencias": comps,
            "elegibilidade": {"CLT": "holerite completo", "Estágio": "bolsa-auxílio, sem INSS, IRRF nem FGTS",
                              "PJ": "sem holerite: emite nota fiscal, fora da folha"},
            "proventos": FOLHA_PROVENTOS,
            "descontos": descontos,
            "encargos_empresa": encargos,
            "plr": plr,
            "emprestimos": emprestimos,
            "reembolsos": reembolsos,
            "ajustes": ajustes,
            "abono_pecuniario": abonos,
            "rodadas": rodadas,
        }

    def gerar(self):
        self.estrutura()
        self.quadro()
        self.historico()
        self.bordas_de_proposito()
        fer = []
        for ano in (self.hoje.year - 1, self.hoje.year, self.hoje.year + 1):
            fer += feriados(ano)
        fer_set = {f["data"] for f in fer if f["abrangencia"] != "ponto facultativo"}
        lic = self.licencas(fer_set)
        pres = self.presenca(fer_set, lic)
        vagas, cands = self.recrutamento()
        periodo, objs, fbs = self.desempenho()
        dados = {
            "meta": {"versao": VERSAO, "seed": None, "hoje": self.hoje.isoformat(), "gerado_por": "data/generator/gerar.py"},
            "empresa": {"nome": "Empresa Exemplo S.A.", "cidade": "São Paulo", "uf": "SP", "pais": "Brasil", "moeda": "BRL"},
            "diretorias": self.diretorias,
            "areas": self.areas,
            "cargos": self.cargos,
            "turnos": [{"nome": k, "entrada": v[0], "saida": v[1]} for k, v in TURNOS.items()],
            "modalidades": MODALIDADES,
            "tipos_contrato": ["CLT", "PJ", "Estágio"],
            "colaboradores": self.pessoas,
            "eventos": sorted(self.eventos, key=lambda e: (e["data"], e["colaborador"])),
            "posicoes_orcadas": self.posicoes_orcadas(),
            "feriados": fer,
            "tipos_licenca": TIPOS_LICENCA,
            "licencas": lic,
            "presenca": pres,
            "vagas": vagas,
            "candidatos": cands,
            "onboarding": self.onboarding(),
            "offboarding": self.offboarding(),
            "periodo_avaliacao": periodo,
            "objetivos": objs,
            "feedbacks": fbs,
            "ativos": self.ativos_patrimonio(),
            "chamados": self.chamados(),
            "anuncios": [{"titulo": t, "texto": x} for t, x in ANUNCIOS],
            "folha": self.folha(),
            "casos_de_borda": self.bordas,
        }
        return dados


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=20261203)
    ap.add_argument("--hoje", default=date.today().isoformat(), help="data de referência (AAAA-MM-DD); padrão: hoje")
    ap.add_argument("--colaboradores", type=int, default=250, help="colaboradores ativos aproximados")
    ap.add_argument("--saida", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "dados.json"))
    a = ap.parse_args()
    g = Gerador(a.seed, date.fromisoformat(a.hoje), a.colaboradores)
    dados = g.gerar()
    dados["meta"]["seed"] = a.seed
    os.makedirs(os.path.dirname(os.path.abspath(a.saida)), exist_ok=True)
    with open(a.saida, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    ativos = [p for p in dados["colaboradores"] if p["ativo"]]
    print(f"{os.path.abspath(a.saida)}")
    print(f"colaboradores: {len(dados['colaboradores'])} ({len(ativos)} ativos) | gênero dos ativos: {dict(Counter(p['genero'] for p in ativos))}")
    print("contratos: " + str(dict(Counter(p['tipo_contrato'] for p in ativos))) + " | níveis: " + str(dict(Counter(p['nivel'] for p in ativos))))
    for k in ("eventos", "licencas", "presenca", "vagas", "candidatos", "onboarding", "offboarding", "objetivos", "feedbacks", "ativos", "chamados", "feriados", "casos_de_borda"):
        print(f"{k}: {len(dados[k])}")
    fo = dados["folha"]
    print("folha: " + ", ".join(f"{k} {len(fo[k])}" for k in ("competencias", "emprestimos", "reembolsos", "ajustes", "abono_pecuniario", "rodadas")))


if __name__ == "__main__":
    main()
