# Lacunas

Uma linha por lacuna encontrada nos cenários. Preenchido a partir da Fase 4; os spikes da Fase 5 completam horas e diff.

| Cenário | Ferramenta | Lacuna | Classe | Tipo (configuração, low-code ou código) | Horas | Validada? | Diff em `custom/` |
| --- | --- | --- | --- | --- | --- | --- | --- |

## Lacunas de ambiente (para subir a ferramenta)

Não são lacunas de cenário: entram em "Custo de operar" (seção 8 do SPEC). Ficam em `tools/<ferramenta>/docker/`, não em `custom/`, porque não mudam o comportamento da ferramenta, só onde ela grava e como sobe.

| Fase | Ferramenta | Lacuna | Classe | Tipo | Horas | Validada? | Onde |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F2 | Horilla | `STATIC_ROOT`, `MEDIA_ROOT` e `LOCALE_PATHS` fixos dentro do código, sem variável de ambiente; o upstream não traz os `.mo` | 1 | configuração (módulo de settings próprio) | 0,3 (estimativa) | sim | [native_settings.py](../tools/horilla/docker/native_settings.py), `setup.ps1` |
| F2 | Horilla | `run_scheduler` com SQLite morre com `database is locked` quando vários jobs rodam juntos | 1 | configuração (`transaction_mode = IMMEDIATE`) | 0,3 (estimativa) | sim, mais de 15 min sem erro; vigiar na F3 | [native_settings.py](../tools/horilla/docker/native_settings.py) |
| F2 | Horilla | Seletor de idioma escondido até a empresa habilitar dois ou mais idiomas | 1 | configuração (tela) | 0,1 | sim | Configurações > System Preferences > Languages |

As horas são estimativas do tempo gasto nesta sessão, que não teve cronômetro por item.

Spike de no máximo 2 horas por lacuna de prioridade alta. Se não fechar no prazo, a lacuna entra com a estimativa e a marca "não validada" (seção 8 do SPEC).
