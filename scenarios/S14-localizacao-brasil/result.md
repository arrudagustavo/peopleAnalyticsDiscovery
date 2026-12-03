# S14: localização Brasil (resultado)

Parcial: só a parte "interface em português" do Horilla, medida no spike de 03/12/2026. CLT, PJ, 13º, férias e feriados ficam para a F4.

| Ferramenta | Classe de cobertura (0 a 4) | Horas | Evidência | Notas |
| --- | --- | --- | --- | --- |
| Horilla (interface pt-BR) | 2 (personalização leve), com um item 3 | 0,4 h de relógio com IA; revisão humana não feita (estimativa abaixo) | [run.md](run.md), [evidence/S14-horilla](../../evaluation/evidence/S14-horilla/) | De fábrica: 77% do catálogo traduzido e tours em inglês. Depois do spike: catálogo completo, tours em português, auditoria de 22 páginas sem nenhum texto do catálogo em inglês. Sobra o que é fixo no código (abaixo). |
| Frappe HRMS | | | | Pendente (F2b) |

Classes: 0 Nativo, 1 Configuração, 2 Personalização leve, 3 Código, 4 Não atende (seção 8 do SPEC).

## Antes e depois (Horilla, 22 páginas auditadas)

| Medida | F2 (de fábrica) | Depois do spike |
| --- | --- | --- |
| Textos visíveis em português | 2.144 | 2.212 |
| Textos do catálogo sem tradução | 67 | 0 |
| Tours guiados em português | 0 de 95 | 95 de 95 (643 passos) |
| Botões e progresso do tour | inglês | português |
| Texto fixo no código Python ("All Company") | inglês | inglês (não feito) |

A auditoria também acusa "work" em todas as páginas, mas é o nome de um ícone do Material Icons, não texto visível.

## O que fica em inglês e exige código

- **"All Company"** no seletor de empresa: o texto está fixo, sem gettext, em `base/context_processors.py` (e em `asset/models.py` e `attendance/models.py`).
- **Datas por extenso e números nos dashboards:** há 70 chamadas `toLocaleDateString('en-US', …)` e similares, em 24 templates e arquivos JS. Exemplo: "Thursday, December 3, 2026" no painel.
- **Planilhas de importação:** colunas e valores aceitos são fixos em inglês ("Badge ID", "Full Day", "First Half"). As mensagens traduzidas citam os nomes em inglês.

Nos três casos a correção exige editar o upstream ou fazer monkeypatch, e o spike não fez nenhum dos dois.

## Esforço e ressalvas

- **Tempo:** o spike levou cerca de 25 min de relógio, das 14:29 às 14:55 de 03/12/2026, com 6 subagentes traduzindo em paralelo (cerca de 44 min de agente somados). Isso não inclui a medição da F2.
- **Volume:** cerca de 37 mil palavras, sendo 14 mil do catálogo e 23 mil dos tours.
- **Revisão humana:** a tradução é de máquina, conferida por script (placeholders e HTML) e por amostragem na tela. Revisar tudo exige um falante com vocabulário de RH. Estimativa: 1.000 a 1.500 palavras por hora, ou seja, 25 a 37 h. A revisão não foi validada.
- **Manutenção:** a cada versão nova do Horilla, rodar de novo o export (mensagens novas no catálogo e tours novos nas migrations) e refazer a cópia do `tourController.js`. O tour tem um texto só, não um por idioma: depois de aplicado, quem usa a interface em inglês vê os tours em português.
