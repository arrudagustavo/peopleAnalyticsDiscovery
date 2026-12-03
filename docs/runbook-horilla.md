# Runbook: Horilla nativo no Windows (Fase 2)

Executado em 03/12/2026, numa máquina Windows 11, com Horilla `2.4.0` (`6c15617`), Python 3.13.17, SQLite, sem Redis e sem Docker. Os comandos e os arquivos estão em [tools/horilla/docker/README.md](../tools/horilla/docker/README.md). Tudo o que é gerado fica em `tools/horilla/runtime/` e `tools/horilla/.venv/`, ambos ignorados pelo git.

## Passos executados

1. **Python.** `python --version` respondeu 3.11.9, fora da faixa 3.12 a 3.14. O launcher `py` tinha o 3.13.17, e o venv foi criado com `py -3.13`. O 3.14 aparecia no `py -0p`, mas o executável não existia mais. O `setup.ps1` agora procura sozinho um Python entre 3.12 e 3.14.
2. **Venv e requirements.** `tools/horilla/.venv`, com `pip install --upgrade pip` antes, como pede o README do Horilla. Todos os pacotes de `requirements.txt` instalaram sem erro no Python 3.13, com `PYTHONDONTWRITEBYTECODE=1` e `--no-compile`.
3. **Configuração sem tocar em `upstream/`.** O `docker/.env` é gerado a partir do `.env.example`, com `SECRET_KEY` e `DB_INIT_PASSWORD` aleatórios, e exportado para o processo. Banco, mídia, staticfiles e traduções foram redirecionados para `runtime/`; o como está no [README da pasta](../tools/horilla/docker/README.md#como-o-horilla-lê-a-configuração) e em [upstream-facts.md](upstream-facts.md#fatos-adicionais-conferidos-na-fase-2-03122026).
4. **Mailpit v1.34.1.** Binário oficial `mailpit-windows-amd64.zip` dos releases do GitHub, com o SHA256 conferido contra o digest do release. Escuta em `127.0.0.1:1025` (SMTP) e `127.0.0.1:8025` (interface).
5. **Teste de e-mail.** `send_mail` pelo backend do Horilla (`base.backends.ConfiguredEmailBackend`), sem servidor cadastrado na tela, caiu no fallback `EMAIL_HOST=127.0.0.1:1025`. O e-mail chegou no Mailpit e ficou registrado com status `sent` no log de e-mails do Horilla.
6. **migrate, collectstatic e compilemessages.** O `compilemessages` falhou na primeira tentativa por falta do `msgfmt` (problema 2 abaixo). Depois de instalar o gettext, rodou sem erros.
7. **Primeiro boot.** `run.ps1 up` subiu o Mailpit, o servidor web e o `run_scheduler` em processos separados, e o Horilla respondeu em `http://127.0.0.1:8001/` em 12,1 s. `/health/` devolveu `{"status": "ok"}`, e o `netstat` mostrou 8001, 1025 e 8025 ligadas só em `127.0.0.1`.
8. **Initialize Database.** Na tela de login: **Initialize Database**, depois o `DB_INIT_PASSWORD`, depois o cadastro do administrador (dados fictícios, usuário `admin`, e-mail `admin@example.test`) e da empresa fictícia (Brasil, São Paulo). Departamento e cargo foram pulados, porque os dados entram na F3. As credenciais locais ficam só no `docker/.env`.
9. **Login.** Funcionou em `http://127.0.0.1:8001/` e abriu o dashboard da versão 2.4.0.
10. **pt-BR.** O idioma foi habilitado pela tela e a interface foi auditada (seção abaixo).
11. **Upstream intocado.** `git -C tools/horilla/upstream status --short --ignored` voltou vazio do começo ao fim: nenhum arquivo novo, nem `.pyc`, `.mo`, banco, mídia ou staticfiles.

## Tempo de setup

| Etapa | Primeira vez | Repetição |
| --- | --- | --- |
| Venv e `pip install -r requirements.txt` | 104 s | 0 s (`-SkipInstall`) |
| Download do Mailpit | ~2 s | 1 s |
| `migrate` (banco vazio) | ~4 min 25 s | 17 s |
| `collectstatic` (5.330 arquivos) | ~17 s | 16 s |
| `compilemessages` | 13 s | 13 s |
| `run.ps1 up` até a porta responder | 12 s | 12 s |
| Initialize Database e primeiro login (manual, pela tela) | ~2 min | n/a |
| **Total automatizado no primeiro setup** | **~7 min** | |

Fora dessas contas: a instalação do gettext pelo mantenedor e o tempo de diagnosticar os problemas abaixo. O esforço da fase, contando os ajustes, foi de cerca de 1 h de relógio do Claude Code.

## Problemas e o que foi feito

| # | Problema | Efeito | O que foi feito |
| --- | --- | --- | --- |
| 1 | `python` aponta para o 3.11; a entrada do 3.14 no `py` está quebrada | O venv seria criado com um Python fora da faixa | O venv foi criado com `py -3.13`, e o `setup.ps1` escolhe o primeiro Python entre 3.12 e 3.14 que funcione |
| 2 | Sem GNU gettext, o `compilemessages` falha: `Can't find msgfmt` | Sem os `.mo`, a interface não traduz | O mantenedor instalou `winget install mlocati.GetText`. O `GnuWin32.GetText` do winget é a versão 0.14, antiga demais (o Django exige 0.19 ou mais) |
| 3 | `STATIC_ROOT`, `MEDIA_ROOT` e `LOCALE_PATHS` ficam fixos em `BASE_DIR` e não aceitam variável; o upstream também não traz os `.mo` | Rodar como está escreveria dentro de `upstream/` | Settings próprio, `docker/native_settings.py`, ativado por `DJANGO_SETTINGS_MODULE`. É lacuna de configuração de ambiente, registrada em [gaps.md](../evaluation/gaps.md) |
| 4 | O `compilemessages` grava o `.mo` ao lado de cada `.po` | Escreveria em `upstream/` | O `setup.ps1` copia os `.po` para `runtime/locale/<app>/` e compila lá, com o `manage.py` rodando a partir de `runtime/` |
| 5 | **O `run_scheduler` morreu depois de 5 min com `database is locked`.** Com SQLite, quando vários jobs rodam juntos, uma transação que lê e depois escreve recebe o erro na hora, sem esperar o `busy_timeout`, e o comando não trata o erro | Os jobs em segundo plano (alertas, presença, sessões) param sem aviso. O `run.ps1 status` mostra "parado" | `transaction_mode = "IMMEDIATE"` no SQLite, via `native_settings.py`. Depois disso o agendador rodou mais de 15 min, com web e auditoria em paralelo, sem nenhum `database is locked`. O upstream recomenda Postgres em produção; com SQLite, o risco continua e é preciso vigiar o `run.ps1 status` |
| 6 | `Start-Process` com saída redirecionada passa os handles do PowerShell para os filhos | `run.ps1 up`, quando chamado por um pipe, não retornava | Os processos sobem via `cmd.exe` com ShellExecute, sem herdar handles |
| 7 | O Mailpit consulta o GitHub para checar a versão | Tráfego de saída sem necessidade | Opção `--disable-version-check` no `run.ps1` |
| 8 | O seletor de idioma não aparece de fábrica: ele exige pelo menos dois idiomas habilitados na empresa. O texto de ajuda da tela diz "deixe vazio para permitir todos", mas vazio esconde o seletor | Em pt-BR só depois de configurar | Configuração pela tela: Configurações > System Preferences > Languages, adicionar Português (Brasil). Classe 1 (configuração) |
| 9 | Erros de JavaScript no console da tela de inicialização: `gettext is not defined` (`static/index/index.js`) e `Accordion is not defined` | Nenhum efeito visível no fluxo de inicialização | Registrado; é do upstream |
| 10 | Avisos do upstream: `collectstatic` com arquivos estáticos duplicados (`pipeline/pipeline.js`, `recruitment/candidate.js`) e `RuntimeWarning` de acesso ao banco durante a inicialização | Só ruído | Registrado |
| 11 | No Windows o servidor é o `runserver` do Django, com `DEBUG=True`, porque o gunicorn não roda no Windows | Serve para o estudo local, não para produção | Registrado para a revisão de segurança (F6) |
| 12 | Rodar o Python do venv com `-I` (modo isolado) ignora as variáveis `PYTHON*`, inclusive `PYTHONDONTWRITEBYTECODE` | Num script que importa o Horilla, grava `__pycache__` dentro de `upstream/` (aconteceu no spike S14: 222 `.pyc`, apagados em seguida) | Não usar `-I` com o Python do venv em scripts que importam o Horilla. Conferir com `git -C tools/horilla/upstream status --short --ignored` |

## pt-BR na tela

Depois de habilitar Português (Brasil), a interface muda pelo seletor (ícone de globo). Para medir o que fica em inglês, 22 páginas principais foram renderizadas como administrador com o idioma pt-br, e cada texto visível foi comparado com o catálogo pt_BR. O script e o resultado estão em `evaluation/evidence/F2-horilla/` ([ptbr_audit.py](../evaluation/evidence/F2-horilla/ptbr_audit.py), [ptbr-audit.json](../evaluation/evidence/F2-horilla/ptbr-audit.json)). A verificação no navegador confirmou o mesmo quadro.

**Em português:** menus, cadastros e listas de funcionário, presença, ausências, folha, contratos, recrutamento, candidatos, onboarding, offboarding, desempenho, relatórios, feriados e configurações. Nas 22 páginas, 2.144 textos visíveis estavam traduzidos.

**Em inglês:**

- **Gráficos e cartões dos dashboards** (62 textos que existem no catálogo, mas sem tradução). Exemplos: "Hire vs Turnover", "Recruitment Pipeline Trend", "Leave Type Breakdown", "Monthly Exits", "Payroll Run Progress", "Attendance Percentage", "Frequent Absentees", "Rejected Candidates by Reason", "Import Data", "Master Data". Concentram-se nos dashboards de presença, recrutamento, folha e offboarding.
- **Textos fixos fora do catálogo** (9): por exemplo "50% or more", "Attendance % by shift", "Most common leave days" e a palavra "work".
- **Partes montadas em JavaScript:** o tour de boas-vindas ("Welcome to Horilla", 7 passos), a data por extenso no dashboard ("Thursday, December 3, 2026") e o cartão "CHECKED IN TODAY". Além disso, o catálogo de JavaScript (`djangojs.po`) tem 85,6% traduzido (154 de 180).
- **Escopo da empresa:** "All Company" aparece em inglês em todas as páginas, embora o catálogo tenha a tradução. O texto não passa pela tradução.

**Traduções questionáveis** (para S14): "Checked In Today" está traduzido como "Data da entrada" no catálogo, o que é errado; "Leave" virou "Licença" e "Onboarding" virou "Integração". O formato de data dos campos segue `dd/mm/aaaa`.

**Depois do spike S14 (03/12/2026):** um catálogo próprio em `tools/horilla/custom/` completou as mensagens que faltavam e corrigiu as erradas, e os tours foram traduzidos no banco. A auditoria das mesmas 22 páginas não acha mais nenhum texto do catálogo em inglês. Ficam em inglês "All Company", as datas por extenso e os nomes de coluna das planilhas de importação, que são fixos no código. Detalhes em [S14 run.md](../scenarios/S14-localizacao-brasil/run.md) e [result.md](../scenarios/S14-localizacao-brasil/result.md). O texto abaixo descreve o estado de fábrica.

**Lacunas para S14:** a tradução da tela é de cerca de 91% no catálogo e alta nas páginas de cadastro. Nos dashboards e nas partes em JavaScript, completar a tradução exige editar os `.po` (fora de `upstream/`, o que é possível porque já compilamos uma cópia em `runtime/locale`) ou contribuir no upstream, então é classe 2 a 3. CLT, PJ, 13º e feriados ainda não foram avaliados; isso é da F4.

## Para o G1 e as próximas fases

- O Horilla sobe com dois comandos (`setup.ps1` uma vez, depois `run.ps1 up`), só em `127.0.0.1`, com Mailpit. O tempo de setup acima entra em "Custo de operar".
- Ficou pendente o Frappe HRMS (F2b, adiada, ambiente a decidir). Pela regra de justiça do SPEC, ele passa pelos mesmos cenários e pelo mesmo registro de horas.
- Na F3, rodar a carga de dados com o agendador ligado e vigiar `database is locked`. Se voltar, a alternativa é Postgres local, que no Windows nativo exige instalar um serviço e, por isso, pede aprovação.
