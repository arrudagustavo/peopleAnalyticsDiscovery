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

A primeira carga leva cerca de 8 min, quase tudo na presença, que passa pelo mesmo fluxo do botão de bater ponto. Uma segunda carga não duplica nada e leva menos de 1 min.

Os painéis de chamados e de offboarding abrem no mês corrente. No começo do mês eles mostram pouco: escolha um período maior no seletor de datas do painel.

Não rode o Python do venv com `-I`: o modo isolado ignora `PYTHONDONTWRITEBYTECODE` e grava `.pyc` em `upstream/`.

## Módulos

| Arquivo | O que grava |
| --- | --- |
| `nucleo.py` | Empresa, diretorias (como tags), áreas, cargos e funções (com posições orçadas), modalidades, tipos de contrato, turnos com tolerância de 5 min, pessoas com vínculo, gestor e salário, feriados e anúncios. Diretores e PJ ficam sem turno, porque não batem ponto |
| `presenca_licencas.py` | Tipos de licença, saldos, solicitações (aprovadas, pendentes, rejeitadas e canceladas), marcações de ponto com atrasos, saídas antecipadas, horas extras, validação e banco de horas. Hoje só tem entrada |
| `recrutamento_ciclo.py` | Vagas, etapas, candidatos, entrevistas, reprovações, onboarding com tarefas, offboarding com aviso prévio, checklist e cartas de demissão, e o histórico de promoções e de mudanças de contrato |
| `desempenho_ativos_chamados.py` | Período, objetivos e resultados-chave, feedbacks com modelo de perguntas, ativos com alocações, chamados de RH e contratos de trabalho. Não gera holerites, porque a folha está fora do escopo do SPEC |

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
