# Horilla: custom

Toda personalização do Horilla fica aqui, nunca em `upstream/`. A preferência é um app Django próprio ou patches versionados, para que o upgrade de versão não quebre o que for feito.

Cada alteração é registrada em [evaluation/gaps.md](../../../evaluation/gaps.md) com o cenário, o tipo (configuração, low-code ou código), as horas e o link para o diff. O tamanho do diff desta pasta é parte da medida de esforço.

## Conteúdo

Tudo veio do spike de tradução pt-BR (S14). O que foi feito e por quê está em [scenarios/S14-localizacao-brasil/run.md](../../../scenarios/S14-localizacao-brasil/run.md).

| Caminho | O que é | Como entra |
| --- | --- | --- |
| `locale/pt_BR/LC_MESSAGES/django.po`, `djangojs.po` | Catálogo próprio com 3.691 mensagens: as que faltavam ou estavam fuzzy no upstream, as que o código usa e o catálogo do upstream nem lista, mais as que estavam erradas | O `setup.ps1` copia para `runtime/locale/custom` e compila. O `native_settings.py` põe essa pasta primeiro em `LOCALE_PATHS` |
| `tours/tours_pt_BR.json`, `tours/apply_tours_ptbr.py` | Texto em inglês e em português dos 95 tours guiados, mais o script que grava no banco | O `setup.ps1` roda o script depois do `migrate`. Ele só troca o texto que ainda é o inglês do upstream |
| `ptbr_ajustes/` | App Django próprio que corrige, na inicialização, textos montados no código sem gettext: frase e valores booleanos do histórico de atividades, menus de ação das telas genéricas e o "Select option" dos selects. Detalhes no docstring de `apps.py` | O `native_settings.py` põe `custom/` no `sys.path` e acrescenta o app em `INSTALLED_APPS` |
| `static/build/js/tourController.js` | Cópia do arquivo do upstream com os botões e o progresso do tour passando pelo `gettext()` | `custom/static` vem primeiro em `STATICFILES_DIRS` (`native_settings.py`) |

Ao subir a versão do Horilla, refaça a cópia do `tourController.js` e rode de novo o export do S14 para pegar mensagens e tours novos.
