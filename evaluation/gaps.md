# Lacunas

Uma linha por lacuna encontrada nos cenários. Preenchido a partir da Fase 4; os spikes da Fase 5 completam horas e diff.

| Cenário | Ferramenta | Lacuna | Classe | Tipo (configuração, low-code ou código) | Horas | Validada? | Diff em `custom/` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S14 | Horilla | Catálogo pt_BR com 2.201 de 9.601 mensagens sem tradução (vazias ou fuzzy), concentradas em dashboards, folha e importação | 2 | configuração (catálogo `.po` próprio, sobreposto ao do upstream) | 0,4 h para todo o spike S14, com tradução por IA; revisão humana estimada em 25 a 37 h | parcial: auditoria de 22 páginas sem texto do catálogo em inglês; revisão humana não feita | [custom/locale](../tools/horilla/custom/locale/) |
| S14 | Horilla | Traduções erradas no catálogo do upstream (Period = "Menstruação", Allowance = "PREÇO", Check-Out = "Reservado", New = "Novidades" e outras) | 2 | configuração (mesmo catálogo) | incluído acima | parcial: 62 mensagens corrigidas (3 delas, "Vacancy" traduzido como férias, achadas na F3 com o painel de recrutamento cheio); as outras ~7,4 mil não foram revisadas | [custom/locale](../tools/horilla/custom/locale/) |
| S14 | Horilla | Os 95 tours guiados (643 passos) são gravados em inglês no banco pelas migrations, sem gettext, e têm um texto só para todos os idiomas | 2 | low-code (script idempotente que grava no banco) | incluído acima | sim, idempotente; na tela, o tour aparece em português | [custom/tours](../tools/horilla/custom/tours/) |
| S14 | Horilla | Botões e progresso do tour ("Next", "Previous", "1 of 7") e o painel "Product Tours" fixos em inglês no JS | 3 | código (cópia do `tourController.js` com `gettext()`) | incluído acima | sim, na tela | [custom/static](../tools/horilla/custom/static/build/js/tourController.js) |
| S14 | Horilla | "All Company" fixo no código Python, sem gettext | 3 | código (exigiria editar o upstream) | 0,5 (estimativa) | não validada, não feito | — |
| S14 | Horilla | Datas e números formatados com `'en-US'` fixo em 70 pontos de 24 templates e arquivos JS (ex.: "Thursday, December 3, 2026" no painel) | 3 | código (exigiria editar o upstream) | 2 a 4 (estimativa) | não validada, não feito | — |
| S14 | Horilla | Planilhas de importação com colunas e valores fixos em inglês ("Badge ID", "Full Day") | 3 | código | não estimado | não validada; as mensagens citam os nomes em inglês | — |
| S14 | Horilla | Idioma padrão fixo em inglês (`LANGUAGE_CODE = "en-us"` no código) e o idioma do navegador é ignorado de propósito: sem escolher no seletor, todo mundo começa em inglês, inclusive no login | 1 | configuração (`LANGUAGE_CODE` no settings próprio) | 0,1 | sim, login e telas em pt-BR sem escolher idioma | [native_settings.py](../tools/horilla/docker/native_settings.py) |

## Achados da carga de dados (F3)

A carga do Horilla mostrou 19 informações do gerador que não cabem no modelo da ferramenta. Por exemplo: o código externo da vaga, a pretensão salarial, o período aquisitivo das férias, o intervalo de almoço e o onboarding de quem não veio do recrutamento. A lista completa, com o contorno usado em cada uma, está em [data/loaders/horilla/README.md](../data/loaders/horilla/README.md#o-que-o-horilla-não-tem-onde-guardar).

Ainda não estão na tabela acima porque não foram testadas como cenário. Cada achado traz o cenário relacionado (S01, S02, S05, S07, S08, S10 ou S14) e entra na tabela quando esse cenário rodar na F4.

## Lacunas de ambiente (para subir a ferramenta)

Não são lacunas de cenário: entram em "Custo de operar" (seção 8 do SPEC). Ficam em `tools/<ferramenta>/docker/`, não em `custom/`, porque não mudam o comportamento da ferramenta, só onde ela grava e como sobe.

| Fase | Ferramenta | Lacuna | Classe | Tipo | Horas | Validada? | Onde |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F2 | Horilla | `STATIC_ROOT`, `MEDIA_ROOT` e `LOCALE_PATHS` fixos dentro do código, sem variável de ambiente; o upstream não traz os `.mo` | 1 | configuração (módulo de settings próprio) | 0,3 (estimativa) | sim | [native_settings.py](../tools/horilla/docker/native_settings.py), `setup.ps1` |
| F2 | Horilla | `run_scheduler` com SQLite morre com `database is locked` quando vários jobs rodam juntos | 1 | configuração (`transaction_mode = IMMEDIATE`) | 0,3 (estimativa) | sim, mais de 15 min sem erro; vigiar na F3 | [native_settings.py](../tools/horilla/docker/native_settings.py) |
| F2 | Horilla | Seletor de idioma escondido até a empresa habilitar dois ou mais idiomas | 1 | configuração (tela) | 0,1 | sim | Configurações > System Preferences > Languages |
| F3 | Horilla | Publicar para o time avaliar: o upstream já traz as travas de produção (`DEBUG=False` liga cookies Secure, proxy HTTPS e checagem de segredos), mas no Windows não há servidor de produção (gunicorn não roda), e atrás de proxy o bloqueio de login só enxerga o IP real com `HORILLA_TRUSTED_PROXIES` | 1 | configuração (túnel da Cloudflare, `runserver` com `DEBUG=False`, proxy confiável e login de avaliação) | 1,5 (estimativa) | sim: login, painéis, CSRF e erro sem detalhes testados pelo link | [online.ps1](../tools/horilla/docker/online.ps1), [_common.ps1](../tools/horilla/docker/_common.ps1) |

As horas são estimativas do tempo gasto nesta sessão, que não teve cronômetro por item.

Spike de no máximo 2 horas por lacuna de prioridade alta. Se não fechar no prazo, a lacuna entra com a estimativa e a marca "não validada" (seção 8 do SPEC).
