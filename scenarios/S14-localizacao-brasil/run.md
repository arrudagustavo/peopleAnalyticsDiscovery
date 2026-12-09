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

### Varredura do front inteiro (F3, 09/12/2026)

Pedido do mantenedor ao avaliar a versão online: o texto do passo de vagas do assistente de recrutamento estava em inglês, e o histórico do candidato mostrava "candidato created", "True" e "False". O pedido foi traduzir o que fosse pertinente no front inteiro.

1. **Mensagens que o catálogo do upstream nem lista.** Um `makemessages` sobre uma cópia do código mostrou 9.628 mensagens em uso. Destas, 195 do Python e dos templates e 5 do JS não tinham tradução em nenhum catálogo: textos novos da 2.4.0, como o assistente de recrutamento, retroativos e reposições da folha e o pedido de demissão. Foram traduzidas, e o script conferiu os placeholders. Agora 0 mensagens do código ficam sem tradução.
2. **Revisão das traduções do upstream.** Das traduções do catálogo do upstream, 7.293 são usadas pelo código e nunca tinham sido revisadas. Foram revisadas por 4 subagentes, com o glossário mais os termos de RH do Brasil: holerite, aviso prévio, período de experiência, data de admissão, salário-base. A regra era corrigir só erro de sentido, termo fora do glossário, inglês sobrando e português de Portugal. Saíram 1.217 correções, por exemplo:
   - "Do you want to send the payslip by mail?" era "Você deseja mandar a oferta de correio por correio?";
   - "Maximum Carryforward" era "Encaravelho máximo";
   - "No Payslips have been generated." era "Nenhum sistema de pagamento foi gerado."

   Os placeholders foram conferidos por script, e 40 correções sorteadas foram lidas à mão. `msgfmt --check` passou.
3. **Textos montados no código.** O app próprio [custom/ptbr_ajustes](../../tools/horilla/custom/ptbr_ajustes/apps.py) não edita o upstream. Na inicialização, ele envolve funções do Horilla:
   - a frase do histórico ("candidato created" vira "registro de candidato criado");
   - os valores booleanos das alterações ("True"/"False" viram "Sim"/"Não");
   - os menus de ação das telas genéricas, que têm rótulo fixo sem gettext mas tradução no catálogo;
   - o "Select option" dos selects.

   Monkeypatch de `setup()` ou `dispatch()` não funcionou. As views genéricas têm `as_view()` próprio, e `@method_decorator(name="dispatch")` guarda o `dispatch()` antes do app subir. O ponto que funcionou foi `render_to_response`.
4. **Varredura.** [varrer_ptbr.py](../../evaluation/evidence/S14-horilla/varrer_ptbr.py) faz GET, como admin e numa cópia do banco, em todas as rotas sem parâmetro e nas que recebem um id (1 a 3). Ficam de fora as que mudam dados (excluir, aprovar, exportar). Repete com cabeçalho HTMX quando a rota só responde a fragmento. Marca como inglês o texto em que a maioria das palavras só aparece nos msgid do catálogo. Resultado: 1.899 rotas e 865 páginas com 200. Sobraram 81 textos fora dos dados fictícios e dos tours, listados em [varredura-ptbr.json](../../evaluation/evidence/S14-horilla/varredura-ptbr.json). Eles ficam registrados como lacuna em `evaluation/gaps.md`:
   - valores crus de campo;
   - `None`;
   - datas em inglês;
   - rótulos de campo sem gettext.
5. **Itens-padrão da folha.** Ficam no banco em inglês, gravados pelo `seed()`. O carregador da folha os renomeia pela `system_key`.

## Frappe HRMS

_Pendente (F2b). Pela regra de justiça, passa pelo mesmo esforço: medir o catálogo, traduzir o que falta e registrar as horas._
