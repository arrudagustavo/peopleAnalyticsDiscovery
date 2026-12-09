# Gerador de dados fictícios

Script Python com Faker pt_BR e seed fixa que gera um único conjunto lógico para as duas ferramentas, seguindo a seção 7 do [SPEC](../../SPEC.md). Cada ferramenta tem um carregador próprio em `data/loaders/<ferramenta>/`, que traduz o mesmo arquivo para o modelo dela.

- Não lê nenhum arquivo externo.
- E-mails em `@example.test`, CPF ausente ou inválido de propósito, salários em faixas inventadas, áreas com nomes genéricos.
- Datas relativas à data de referência (`--hoje`, padrão: o dia da execução). A mesma seed com a mesma `--hoje` gera o mesmo arquivo, byte a byte.
- A saída vai para `data/out/dados.json`, que está no `.gitignore`.
- A seção `folha` usa um gerador aleatório próprio, derivado da seed, para não mudar as outras seções. Suas tabelas (INSS, IRRF, valores de benefícios) são aproximadas e fictícias, só para teste, sem valor legal.

## Como rodar

```powershell
py -3.13 -m venv data\generator\.venv
data\generator\.venv\Scripts\python.exe -m pip install -r data\generator\requirements.txt
data\generator\.venv\Scripts\python.exe data\generator\gerar.py --seed 20261203 --hoje 2026-12-03
```

Parâmetros: `--seed` (padrão 20261203), `--hoje` (AAAA-MM-DD), `--colaboradores` (ativos aproximados, padrão 250) e `--saida`.

Para o Horilla, `tools\horilla\docker\load-data.ps1` gera o arquivo (se faltar) e carrega.

## O que sai

| Seção | Conteúdo (com os padrões) |
| --- | --- |
| `empresa`, `diretorias`, `areas`, `cargos` | 1 empresa fictícia, 6 diretorias, 25 áreas e os cargos de cada área: diretor, coordenador, especialista, analista (júnior, pleno e sênior), assistente e estagiário |
| `colaboradores` | Cerca de 260 ativos e 40 desligados nos últimos 24 meses, com gênero (cerca de 52% mulheres, 47% homens e 1% outro), contrato CLT, PJ ou estágio, turno, modalidade, salário e gestor. Inclui recém-admitidos com 20, 30 e 45 dias de casa (S01) |
| `eventos` | Admissões, desligamentos, readmissões, promoções e mudanças de CLT para PJ |
| `posicoes_orcadas` | Posições orçadas por cargo, às vezes diferentes das ocupadas (S03) |
| `feriados` | Nacionais, estadual (SP) e municipal (São Paulo) do ano anterior ao seguinte, com Carnaval, Sexta-feira Santa e Corpus Christi calculados pela Páscoa |
| `tipos_licenca`, `licencas` | Férias, licença médica, maternidade, paternidade, folga compensatória, folga de aniversário e licença não remunerada, com solicitações aprovadas, pendentes, rejeitadas e canceladas |
| `presenca` | Entrada e saída dos últimos 60 dias, com atrasos, saídas antecipadas, horas extras e faltas. Hoje tem só entrada |
| `vagas`, `candidatos` | 16 vagas abertas e fechadas, candidatos em todas as etapas, origem, motivo de reprovação e entrevistas |
| `onboarding`, `offboarding` | Tarefas de quem entrou nos últimos 60 dias; desligamentos concluídos e em andamento, com entrevista de saída e checklist de 4 tarefas (uma por etapa) |
| `periodo_avaliacao`, `objetivos`, `feedbacks` | Semestre atual, objetivos com resultados-chave e feedbacks do gestor |
| `ativos`, `chamados`, `anuncios` | Notebooks, monitores, celulares e outros itens alocados; chamados de RH; avisos internos |
| `folha` | Regras e eventos da folha dos 6 meses fechados antes de `--hoje`: moeda, proventos (vale-refeição, gratificação de função, auxílio home office, auxílio-transporte do estágio, PLR), descontos (INSS progressivo, IRRF com isenção até R$ 5 mil e dedução por dependente, vale-transporte, plano de saúde), encargos (FGTS e INSS patronal), 15 empréstimos e adiantamentos, 40 reembolsos, 10 diferenças e devoluções, 6 pedidos de abono pecuniário e as rodadas de cada mês. Os valores dos holerites não vêm daqui: saem do cálculo de cada ferramenta. CLT tem holerite completo, estágio recebe bolsa sem INSS, IRRF nem FGTS, PJ fica fora da folha |
| `casos_de_borda` | O que foi plantado de propósito (abaixo) |

## Casos de borda plantados

- Especialista cadastrado com cargo de diretor.
- Coordenador sem ninguém na equipe (a equipe responde a outro coordenador).
- Desligados que reaparecem: readmitidos com o mesmo cadastro.
- Duas pessoas com o mesmo nome completo.
- Duas vagas com o mesmo código no sistema de recrutamento externo.
- Posições orçadas diferentes das ocupadas.
- Alguns CPFs inválidos (`111.111.111-11` e parecidos); a maioria fica sem CPF.
