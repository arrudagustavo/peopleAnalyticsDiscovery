# Fatos da seção 3 do SPEC, conferidos no código

Fase 1, 03/12/2026. Cada item marcado "confirmar" na seção 3 do [SPEC](../SPEC.md) foi verificado no código dos submodules, nas tags de [versions.md](versions.md). Os links apontam para o arquivo no commit fixado. Nenhum container foi iniciado: o que só dá para ver com a instância rodando fica como **pendente F2**.

Vereditos: **confirmado** (o código bate com o SPEC), **ajustado** (o SPEC estava incompleto ou um pouco diferente), **pendente F2**.

## Horilla 2.4.0

| Item | Veredito | O que o código mostra |
| --- | --- | --- |
| Licença | Confirmado | LGPL-2.1, no arquivo [LICENSE](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/LICENSE). |
| Stack | Confirmado | Django `~=5.2.17` e gunicorn 23 em [requirements.txt#L28](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/requirements.txt#L28); imagem `python:3.12-slim` no [Dockerfile#L2](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/Dockerfile#L2); `postgres:16-alpine` e `redis:7-alpine` no [docker-compose.yml#L80](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/docker-compose.yml#L80). O compose tem ainda um serviço `scheduler` (jobs em segundo plano) e um `nginx` no perfil `production`. |
| Dependências | Confirmado | Nada além do próprio app, Postgres e Redis. |
| Subir local | Ajustado | O compose de desenvolvimento sobe **sem** `.env`: as variáveis de dev já vêm no próprio arquivo, com segredos fracos de propósito. O `.env.dist` só é obrigatório no compose de produção (`docker-compose.prod.yml`). Atenção para a F2: o compose publica [`8000:8000`](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/docker-compose.yml#L12) em todas as interfaces, e o nginx publica `80:80`. Vamos precisar de um compose próprio em `tools/horilla/docker/` ligado em `127.0.0.1:8001`. |
| Módulos | Confirmado | Apps Django `recruitment`, `onboarding`, `offboarding`, `attendance`, `leave`, `payroll` e `pms` (performance) na raiz. Também há `asset`, `helpdesk`, `project`, `horilla_audit`, `horilla_ldap`, `biometric` e `geofencing`. |
| API | Confirmado | App `horilla_api` em Django REST Framework, montado em `/api/` e `/api/v1/` ([apps.py#L35](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla_api/apps.py#L35)). A autenticação é JWT (simplejwt) com escopo por empresa e todas as rotas exigem login ([settings/base.py#L110](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla/settings/base.py#L110)); o token de acesso vale 60 minutos e o de refresh, 30 dias. Há rotas para auth, employee, recruitment, onboarding, offboarding, pms, payroll, leave, attendance e outras, além de Swagger em `/api/docs/`. Se a API cobre os campos de S05 e S07, só a Fase 4 dirá. |
| Português do Brasil | Confirmado, tela pendente F2 | `pt-br` está em `LANGUAGES` ([settings/base.py#L381](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla/settings/base.py#L381)). O arquivo `horilla/locale/pt_BR/LC_MESSAGES/django.po` tem cerca de 91% das mensagens traduzidas (8.587 de 9.421). |

## Frappe HRMS v16.60.2 (com frappe v16.62.2 e ERPNext v16.62.0)

| Item | Veredito | O que o código mostra |
| --- | --- | --- |
| Licença | Confirmado | HRMS e ERPNext em GPL-3.0 (`license.txt`); o frappe em MIT. Ver [versions.md](versions.md). |
| Stack e banco | Confirmado | Frappe Framework em Python (o v16 pede Python 3.14) e JavaScript. O Vue 3 aparece no app do colaborador (`frontend/` do HRMS) e como dependência do frappe; o restante do sistema usa a interface padrão do Frappe. O banco padrão é **MariaDB**: `mariadb:10.8` no [hrms/docker](https://github.com/frappe/hrms/blob/81ab63c79fcbc8e0129dd24b9d25c75d9302bafd/docker/docker-compose.yml#L4) e `mariadb:11.8` no override do frappe_docker. O frappe_docker também traz um override de Postgres, mas o caminho padrão e o mais testado é MariaDB. Redis entra como cache e fila. |
| Dependência do ERPNext | Confirmado | Está no código, não só nos relatos da comunidade: `required_apps = ["frappe/erpnext"]` em [hooks.py#L7](https://github.com/frappe/hrms/blob/81ab63c79fcbc8e0129dd24b9d25c75d9302bafd/hrms/hooks.py#L7), e `erpnext >=16.50.0,<17.0.0` em [pyproject.toml#L82](https://github.com/frappe/hrms/blob/81ab63c79fcbc8e0129dd24b9d25c75d9302bafd/pyproject.toml#L82). |
| Subir local | Ajustado | O `hrms/docker` sobe em `localhost:8000`, como diz o SPEC, mas **não serve para versão fixada**: usa `frappe/bench:latest`, roda `bench get-app erpnext` e `bench get-app hrms` sem versão ([init.sh#L27](https://github.com/frappe/hrms/blob/81ab63c79fcbc8e0129dd24b9d25c75d9302bafd/docker/init.sh#L27)), deixa a senha do MariaDB em `123` e liga o `developer_mode`. Pelo bench, o README cita `hrms.local:8080` (o SPEC dizia `hrms.localhost:8080`). Na F2 o caminho é o frappe_docker com imagem própria (`apps.json` com as três tags), publicado em `127.0.0.1:8002`. A imagem pronta do frappe_docker v4.3.1 é `frappe/erpnext:v16.61.0`, sem HRMS. |
| Recrutamento | Confirmado | Existe, embora o README não cite: doctypes `Job Opening`, `Job Applicant`, `Job Offer`, `Interview`, `Interview Round`, `Interview Feedback` e `Staffing Plan` em `hrms/hr/doctype/`. |
| Organograma | Confirmado | Página `organizational_chart` em `hrms/hr/page/organizational_chart/`. |
| Outros módulos citados | Confirmado | Doctypes `Employee Onboarding`, `Employee Separation`, `Exit Interview`, `Employee Promotion`, `Employee Transfer` e `Appraisal Cycle`. |
| API | Confirmado | A REST do framework expõe todo doctype em `/api/resource/<doctype>` (GET, POST, PUT e DELETE, [api/v1.py#L147](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/api/v1.py#L147)), e existe também uma `/api/v2`. A autenticação aceita `Authorization: token <api_key>:<api_secret>` ([auth.py#L707](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/auth.py#L707)), OAuth bearer e sessão. Os doctypes de RH entram como qualquer outro doctype, respeitando as permissões do usuário do token. |
| Português do Brasil | Confirmado, tela pendente F2 | Há arquivos `pt_BR.po` nos três apps, com cobertura desigual: HRMS cerca de 98% (2.133 de 2.172), ERPNext cerca de 87% (10.485 de 12.092) e frappe cerca de 73% (5.823 de 8.021). Como o frappe é o que desenha menus, listas e formulários, é provável que parte da tela apareça em inglês. Confirmar na F2. |

## Como os números foram obtidos

- **Tradução**: um script local contou, em cada `.po`, as entradas com `msgid` não vazio e quantas têm `msgstr` preenchido. Entradas marcadas como `fuzzy` contam como traduzidas, então os percentuais são aproximados.
- **Versões e licenças**: `git ls-remote` nos repositórios oficiais, a API do GitHub (`/license` e `/compare/<tag>...<branch>`) e a leitura dos arquivos nos submodules.

## Pendente para a Fase 2

- ~~Ver o idioma pt-BR funcionando na tela das duas ferramentas e medir o que fica em inglês.~~ Feito para o Horilla na F2; o resultado está em [runbook-horilla.md](runbook-horilla.md#pt-br-na-tela). Para o Frappe, fica para a F2b.
- Confirmar que as três versões do Frappe sobem juntas numa imagem própria (F2b, adiada).
- ~~Confirmar que o Horilla fica acessível só em `127.0.0.1:8001` e medir o tempo de setup.~~ Feito na F2 ([runbook-horilla.md](runbook-horilla.md)). O Frappe em `127.0.0.1:8002` fica para a F2b.

## Fatos adicionais conferidos na Fase 2 (03/12/2026)

### Horilla 2.4.0

| Item | O que o código mostra |
| --- | --- |
| SQLite e Redis opcional | Aceita os dois. Sem `DATABASE_URL`, usa `DB_ENGINE` e `DB_NAME`, e o padrão é SQLite ([settings/base.py#L235](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla/settings/base.py#L235)). O `.env.dist` diz que o Redis é "optional for runserver/SQLite" ([.env.dist#L70](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/.env.dist#L70)); sem `REDIS_URL` o cache fica em memória. Para SQLite o upstream liga WAL e `busy_timeout`, mas isso não basta para o `run_scheduler` (ver o runbook). |
| Fuso padrão | `Asia/Kolkata` ([settings/base.py#L372](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla/settings/base.py#L372)), ajustável pela variável `TIME_ZONE`. Aqui usamos `America/Sao_Paulo`. |
| Onde lê o `.env` | Só em `upstream/.env` (`env.read_env(BASE_DIR/.env, overwrite=False)`, [settings/base.py#L29](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla/settings/base.py#L29)), e o ambiente do processo tem prioridade. Por isso os scripts exportam as variáveis em vez de criar esse arquivo. |
| Caminhos fixos | `STATIC_ROOT`, `MEDIA_ROOT` e `LOCALE_PATHS` ficam dentro do código e não aceitam variável ([settings/base.py#L290](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla/settings/base.py#L290)). O upstream também não traz os `.mo` compilados. Sem editar o upstream, a saída foi um módulo de settings próprio. |
| E-mail | O backend `base.backends.ConfiguredEmailBackend` usa primeiro o servidor cadastrado na tela (Configurações > Servidor de e-mail). Sem cadastro, usa os `EMAIL_*` dos settings do Django ([base/backends.py#L100](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/base/backends.py#L100)). Todo envio fica registrado no `EmailLog`. |
| Override de template (spike S14) | Não funciona por `TEMPLATES["DIRS"]`: `horilla/decorators.py` reescreve `TEMPLATES[0]["DIRS"]` para `BASE_DIR/templates` quando é importado ([decorators.py#L22](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/horilla/decorators.py#L22)). Arquivos estáticos podem ser sobrepostos por `STATICFILES_DIRS`. |
| Tours guiados (spike S14) | O app `horilla_tour` grava os 95 tours em inglês no banco, pelas migrations 0002 a 0087. O texto não passa pelo gettext e há um só por tour, para todos os idiomas. Os botões vêm fixos do driver.js ([tourController.js](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/static/build/js/tourController.js)). |
| Catálogo pt_BR (spike S14) | 9.601 mensagens, das quais 2.201 sem tradução (860 vazias e 1.341 fuzzy). Datas e números nos dashboards usam `'en-US'` fixo em 70 pontos de 24 arquivos, e "All Company" é texto fixo sem gettext ([base/context_processors.py#L48](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/base/context_processors.py#L48)). |

### Frappe v16.62.2: telemetria "pulse"

Fonte principal: [frappe/utils/telemetry/pulse/client.py](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/utils/telemetry/pulse/client.py).

- **Vem habilitado por padrão?** Na prática, não numa instalação própria. O `is_enabled()` ([client.py#L10](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/utils/telemetry/pulse/client.py#L10)) exige três coisas:
  - um `pulse_api_key` no `site_config.json` ou no `common_site_config.json`;
  - `developer_mode` desligado;
  - a opção "Allow Sending Usage Data" marcada em System Settings.

  Essa opção **vem marcada por padrão** (`enable_telemetry`, default `1`, [system_settings.json#L594](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/core/doctype/system_settings/system_settings.json#L594)). Já o `pulse_api_key` não é definido por frappe, erpnext, hrms nem frappe_docker: no frappe ele só é lido, e a busca de código do GitHub não achou a chave nos outros três repositórios (essa busca cobre só a branch padrão de cada um). Sem a chave, o pulse fica desligado. Ele é pensado para sites do Frappe Cloud, onde a chave existe. A opção `pulse_force_enabled` liga o pulse mesmo com System Settings desmarcado, desde que a chave exista.
- **Para onde envia?** Para `https://pulse.m.frappe.cloud` (`DEFAULT_PULSE_HOST`, [utils.py#L7](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/utils/telemetry/pulse/utils.py#L7)), ou para o host em `pulse_host`, se configurado:
  - eventos em lote em `/api/method/pulse.api.bulk_ingest`, por um job agendado ([hooks.py#L299](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/hooks.py#L299));
  - `identify` e `alias` direto.

  Cada evento leva nome, app, site, usuário anonimizado com hash salgado por site, o time do Frappe Cloud (`fc_team`) e propriedades. No navegador, o desk carrega `pulse_client.js` desse mesmo host. Atenção: o envio da fila só depende da chave, não do consentimento. Eventos enfileirados enquanto a telemetria estava ligada são enviados mesmo depois do opt-out ([client.py#L143](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/utils/telemetry/pulse/client.py#L143)).
- **Como desligar?** Qualquer um destes basta:
  - não definir `pulse_api_key` (é o estado padrão de um site próprio);
  - desmarcar "Allow Sending Usage Data" em System Settings, ou "Share usage data" no setup wizard, caixa que só aparece se houver pulse ou Sentry;
  - ligar `developer_mode`.

  Na F2b vamos conferir no `site_config.json` que não há `pulse_api_key` e desmarcar a opção em System Settings. A mesma opção também controla o Sentry, que só envia se houver `FRAPPE_SENTRY_DSN` no ambiente ([boot.py#L664](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/frappe/boot.py#L664)).

### Frappe HRMS v16.60.2: localização

- Os `regional_overrides` do HRMS só cobrem a **Índia**: três funções de isenção de HRA e de imposto com alívio marginal ([hooks.py#L312](https://github.com/frappe/hrms/blob/81ab63c79fcbc8e0129dd24b9d25c75d9302bafd/hrms/hooks.py#L312)). Em `hrms/regional/` há ainda uma pasta `united_arab_emirates` com um `setup.py`, que não é override. Não há nada para o Brasil (CLT, 13º, férias, feriados), o que pesa em S14.
