# Carregador do Horilla

Lê `data/out/dados.json` (do [gerador](../../generator/README.md)) e grava no Horilla pelo ORM do próprio Horilla, passando pelos `save()`, signals e funções que as telas usam. Assim os painéis calculam os números do mesmo jeito que fariam com dados digitados.

## Como rodar

```powershell
powershell -ExecutionPolicy Bypass -File tools\horilla\docker\load-data.ps1
```

O script:

1. gera o `dados.json`, se ele não existir (ou se você passar `-Regerar`);
2. para os serviços;
3. faz backup do banco em `tools/horilla/runtime/db/backups/`;
4. carrega os dados;
5. sobe os serviços de novo.

A primeira carga leva cerca de 8 min, quase tudo na presença, que passa pelo mesmo fluxo do botão de bater ponto. A folha soma uns 40 s (cerca de 1.500 holerites). Uma segunda carga não duplica nada e leva menos de 1 min.

Para carregar só a folha num banco que já tem o resto, passe `--so folha` ao `carregar.py` (o núcleo sempre roda, para montar o contexto).

Os painéis de chamados e de offboarding abrem no mês corrente. No começo do mês eles mostram pouco: escolha um período maior no seletor de datas do painel.

Não rode o Python do venv com `-I`: o modo isolado ignora `PYTHONDONTWRITEBYTECODE` e grava `.pyc` em `upstream/`.

## Módulos

| Arquivo | O que grava |
| --- | --- |
| `nucleo.py` | Empresa, diretorias (como tags), áreas, cargos e funções (com posições orçadas), modalidades, tipos de contrato, turnos com tolerância de 5 min, pessoas com vínculo, gestor e salário, feriados e anúncios. Diretores e PJ ficam sem turno, porque não batem ponto |
| `presenca_licencas.py` | Tipos de licença, saldos, solicitações (aprovadas, pendentes, rejeitadas e canceladas), marcações de ponto com atrasos, saídas antecipadas, horas extras, validação e banco de horas. Hoje só tem entrada |
| `recrutamento_ciclo.py` | Vagas, etapas, candidatos, entrevistas, reprovações, onboarding com tarefas, offboarding com aviso prévio, checklist e cartas de demissão, e o histórico de promoções e de mudanças de contrato |
| `desempenho_ativos_chamados.py` | Período, objetivos e resultados-chave, feedbacks com modelo de perguntas, ativos com alocações, chamados de RH e contratos de trabalho |
| `folha.py` | Moeda R$, títulos em pt-BR dos itens-padrão da folha, proventos e descontos (INSS progressivo, IRRF, vale-transporte, plano de saúde, FGTS e INSS patronal como encargo), estruturas salariais CLT e estágio, empréstimos e adiantamentos com parcelas, reembolsos, abono pecuniário, devoluções e diferenças, e as rodadas de folha de jun. a nov. de 2026 com os holerites calculados pelo próprio Horilla. Regras aproximadas e fictícias, sem valor legal |

### Como a folha foi montada

- Cada holerite sai de `payroll_calculation` + `save_payslip`, dentro de uma rodada criada por `create_batch`, como no assistente de rodada de folha. Os meses de jun. a out. ficaram pagos. Novembro ficou dividido em rodadas: Operações e Comercial e Pessoas e Financeiro pagas, Tecnologia aprovada, Marketing em revisão e os admitidos no mês em rascunho. Assim o funil e a cobertura do painel têm todas as etapas.
- Os holerites não leem o resumo de ponto. O gerador só tem ponto dos últimos 60 dias, e no banco carregado sábado e domingo contam como dia útil (não há folga semanal em "Company Leaves"). A rodada leria cerca de 10 faltas por mês por pessoa. Cada holerite é calculado como na tela "Create Payslip" (sem resumo), que só desconta licença não remunerada.
- Os itens-padrão de empréstimo, adiantamento, reembolso e abono passaram a não tributáveis, e as parcelas de empréstimo e de adiantamento passaram a pós-imposto. No Horilla eles vêm tributáveis e pré-imposto, o que jogava o empréstimo na base do IRRF.
- O painel abre no último mês fechado pela data de hoje. Se a carga for feita em janeiro, ele abre em dezembro, sem holerites: escolha o período no seletor.

## O que o Horilla não tem onde guardar

Cada item é uma informação do gerador que não cabe no modelo do Horilla. Eles servem de insumo para os cenários da F4 (entre parênteses, o cenário relacionado).

**Recrutamento e ciclo de vida**
- Código externo da vaga: não há campo próprio. Ficou na descrição, sem regra de unicidade, e o código duplicado passa sem aviso (S05).
- Pretensão salarial do candidato: não há campo.
- Etapa em que o candidato foi reprovado: o Horilla move a pessoa para "Reprovados" e perde a etapa. Ela fica só no texto.
- Etapa "Proposta": não existe esse tipo de etapa. Entrou como entrevista, com a proposta marcada como enviada.
- Onboarding: só funciona com candidatos. Os admitidos recentes entraram como candidatos contratados de uma vaga própria, "Admissões recentes (integração)", que aparece nos gráficos de recrutamento (S01, S02).
- Tarefas de onboarding: não têm prazo próprio (S02).
- Entrevista de saída: nota e recomendação não têm campo e ficaram no texto do motivo (S08).
- O gráfico de saídas por mês do offboarding conta só cartas de demissão. As saídas involuntárias aparecem só no turnover do painel principal (S10).
- Readmissão: o Horilla guarda um vínculo por pessoa, então o desligamento anterior dos readmitidos não entra no turnover (S07).
- Promoções e mudanças de contrato: ficam só no histórico da ficha, sem painel ou relatório (S07, S10).

**Contratos, ativos e chamados**
- Tipo de contrato (CLT, PJ ou estágio): o contrato não tem esse campo. O tipo ficou no nome do contrato e no tipo de colaborador.
- Status "Em manutenção" do ativo: o Horilla não tem, e o ativo virou "indisponível".
- Chamados: "Resolvido" e "Fechado" viram o mesmo status.

**Licenças e presença**
- Cor do tipo de licença: o Horilla só tem ícone.
- Período aquisitivo das férias CLT: o Horilla não tem. Ficou um saldo anual de 30 dias, que zera em janeiro (S14).
- Regra de 1 ano de casa para férias: o Horilla lista a condição "tempo de serviço", mas não a aplica. A regra ficou no carregador (S14).
- Licença-maternidade e paternidade: a condição de gênero aceita um valor só, então as pessoas com gênero "outro" não recebem nenhuma das duas.
- Intervalo de almoço: o Horilla conta a jornada de ponta a ponta. O mínimo do turno foi ajustado para 9 h no Comercial e 8h20 nos turnos de loja.
- Falta: não desconta do banco de horas.

**Folha** (regras aproximadas e fictícias; o que falta é do Horilla, não da lei)
- 13º salário: não existe, nem a provisão mensal.
- Férias + 1/3: não há cálculo de férias. O dia de férias é pago como dia normal, sem o terço.
- Rescisão: não há cálculo de verbas rescisórias. O Horilla só gera holerite para quem está ativo e com contrato ativo ou vencido; contrato "terminated" fica fora. Por isso os desligados no semestre não têm holerite, nem dos meses que trabalharam.
- INSS progressivo: não há tabela própria. Virou um desconto por fórmula (`min`/`max` por faixa) sobre salário + gratificação, que alguém tem de reescrever a cada ano.
- IRRF: o Horilla trabalha com renda anual (mês x 12). As faixas mensais foram multiplicadas por 12, a dedução por dependente virou "dedução padrão" (um filing status por número de filhos, de 0 a 3) e a isenção até R$ 5 mil virou "rebate". A redução gradual entre R$ 5 mil e R$ 7.350 não cabe, então quem ganha pouco acima de R$ 5 mil paga a tabela cheia. Também não há desconto simplificado nem acumulado do ano.
- PLR: tem tributação exclusiva, com tabela própria. Ficou como provento não tributável.
- FGTS: não há encargo sem desconto. Virou um desconto de R$ 0 com a parte da empresa (8%), que aparece no holerite como uma linha zerada. O INSS patronal (20%) foi pendurado no desconto do INSS, sem RAT nem terceiros.
- Tipo de contrato: a folha não distingue CLT, estágio e PJ. Os PJ têm contrato de folha (criado pelo próprio Horilla ao cadastrar a pessoa) e aparecem como "Não gerado" na cobertura da rodada. O carregador separa os tipos pelo nome do contrato.
- Condição por modalidade: não há. Auxílio home office e vale-transporte foram dados a uma lista fixa de pessoas, que não acompanha mudanças de modalidade.
- Vale-refeição: entrou como provento não tributável. No Brasil é benefício pago fora do holerite.
- Empréstimo consignado e adiantamento: o valor entra como provento no holerite do mês da concessão, o que infla o bruto e o ranking de maiores salários. No consignado quem paga é o banco. O adiantamento quinzenal não existe: é descontado no mês seguinte.
- Abono pecuniário: o "leave encashment" usa um valor por dia único para todos, nas configurações gerais. O certo seria salário/30 + 1/3. O carregador usou a mediana dos pedidos e deixou o valor esperado na descrição. Só há pedidos pendentes e rejeitados, porque aprovar desconta o saldo de férias.
- Diferenças (arrears): com uma diferença confirmada, a lista "Arrears & Recovery" dá erro 500 no SQLite, porque `PayAdjustment.payslip()` usa `__contains` em JSONField. As 7 diferenças ficaram em rascunho; as 3 devoluções estão confirmadas e descontadas.
- Data de pagamento: não há "5º dia útil". Ficou o dia 5 do mês seguinte.
- Adicional noturno: não se aplica, porque o turno Tarde acaba às 22h. O Horilla só pagaria um valor por presença no turno, a partir do ponto.
- Conversão de pontos de bônus: não tem equivalente e não foi usada.
