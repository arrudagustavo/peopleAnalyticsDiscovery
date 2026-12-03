# S14: localização Brasil (passos executados)

Registre aqui, para cada ferramenta, os passos na ordem em que foram feitos, com comandos, telas e dados fictícios usados.

## Horilla

### Interface em português (spike de 03/12/2026, antes da F4)

Pedido do mantenedor ao ver o tour de boas-vindas em inglês: traduzir o máximo possível da interface. Foi feito como spike, numa branch própria, com o upstream intocado. A parte de CLT, PJ, 13º, férias e feriados deste cenário continua para a F4.

1. **Medir o que falta.** O catálogo pt_BR do upstream tem 9.601 mensagens (`django.po` e `djangojs.po`). Destas, 2.201 (23%) não têm tradução: 860 vazias e 1.341 marcadas como fuzzy, que o `msgfmt` descarta. Os 95 tours guiados (643 passos, cerca de 23 mil palavras) ficam gravados em inglês no banco, sem passar pelo gettext. O script é o [export_batches.py](../../evaluation/evidence/S14-horilla/export_batches.py).
2. **Traduzir.** A tradução foi feita por subagentes do Claude Code, em 6 lotes paralelos (3 do catálogo, cerca de 14 mil palavras, e 3 dos tours), com um [glossário](../../evaluation/evidence/S14-horilla/glossario.json) comum. Cada lote conferiu por script que os placeholders (`%(nome)s`, `{0}`, HTML) batem com o original. Não houve revisão humana linha a linha.
3. **Corrigir traduções erradas do upstream.** O glossário saiu das traduções existentes e trouxe erros de sentido. Exemplos: Period = "Menstruação", Allowance = "PREÇO", Check-Out = "Reservado", Overtime = "Tempo Exterior", Resignation = "Desistência", Employee Shift = "Mudança de funcionário", Rotating Work Type = "Girar Tipo de Trabalho", New = "Novidades". Foram corrigidas 59 mensagens em que esses termos aparecem e os rótulos que os tours citam. As outras cerca de 7,4 mil traduções do upstream não foram revisadas.
4. **Mensagens de importação de planilha.** As colunas e os valores aceitos são fixos em inglês no código (por exemplo `"Badge ID"`, `"Full Day"`). As mensagens que os citam mantêm o nome em inglês, para o usuário achar a coluna.
5. **Catálogo próprio.** [build_po.py](../../evaluation/evidence/S14-horilla/build_po.py) gera `tools/horilla/custom/locale/pt_BR/LC_MESSAGES/{django,djangojs}.po`, só com as mensagens novas ou corrigidas. `msgfmt -c` passou sem erro. O `setup.ps1` copia esse catálogo para `runtime/locale/custom` e o `native_settings.py` o põe primeiro em `LOCALE_PATHS`; o resto continua vindo do upstream.
6. **Tours.** `custom/tours/tours_pt_BR.json` guarda o inglês e o português de cada título e descrição. O `setup.ps1` roda `custom/tours/apply_tours_ptbr.py`, que troca o texto no banco só onde ele ainda é exatamente o inglês do upstream. Primeira execução: 1.472 campos trocados. Segunda: 0 trocados e 1.472 já em português (idempotente).
7. **Botões do tour.** "Next →", "← Previous", "Done" e "1 of 7" vêm fixos do driver.js, e "Product Tours" fica fixo no `tourController.js`. Override de template não funciona, porque `horilla/decorators.py` reescreve `TEMPLATES[0]["DIRS"]` ao ser importado. A saída foi uma cópia do `tourController.js` em `custom/static/`, com 6 linhas a mais passando os textos pelo `gettext()`. `custom/static` vem primeiro em `STATICFILES_DIRS`.
8. **Aplicar e conferir.** `run.ps1 down`, `setup.ps1 -SkipInstall` e `run.ps1 up`. Depois veio a mesma auditoria de 22 páginas da F2 ([ptbr-audit.json](../../evaluation/evidence/S14-horilla/ptbr-audit.json)). Na tela, o painel mostrou "Entradas hoje", e o tour "Primeiros passos" apareceu todo em português, inclusive "1 de 6", "← Anterior" e "Próximo →". O passo "Navigation" do tour do painel virou "Navegação". `git -C tools/horilla/upstream status --short --ignored` voltou vazio.

## Frappe HRMS

_Pendente (F2b). Pela regra de justiça, passa pelo mesmo esforço: medir o catálogo, traduzir o que falta e registrar as horas._
