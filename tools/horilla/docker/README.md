# Horilla: como subir (nativo no Windows, sem Docker)

A pasta mantém o nome `docker/` do SPEC, mas aqui o Horilla roda direto no Windows: Python num venv, SQLite, sem Redis, com um Mailpit local para os e-mails. Nada é escrito em `upstream/`. Passo a passo, tempos e problemas estão em [docs/runbook-horilla.md](../../../docs/runbook-horilla.md).

## Pré-requisitos

- Python 3.12, 3.13 ou 3.14. O `setup.ps1` procura pelo launcher `py` e depois pelo `python`.
- GNU gettext (`msgfmt`) para compilar as traduções: `winget install mlocati.GetText` e depois um terminal novo.
- Internet no primeiro setup, para o pip e para baixar o Mailpit.

## Comandos

Rode a partir da raiz do repositório:

```powershell
powershell -ExecutionPolicy Bypass -File tools\horilla\docker\setup.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File tools\horilla\docker\run.ps1 up
```

```powershell
powershell -ExecutionPolicy Bypass -File tools\horilla\docker\run.ps1 status
```

```powershell
powershell -ExecutionPolicy Bypass -File tools\horilla\docker\run.ps1 down
```

- `setup.ps1` é idempotente. Ele:
  - cria o venv em `tools/horilla/.venv` e instala os requirements (com o pip atualizado antes);
  - cria `docker/.env` a partir do `.env.example`, gerando `SECRET_KEY` e `DB_INIT_PASSWORD`;
  - baixa o Mailpit oficial, conferindo o SHA256;
  - roda `migrate`, `collectstatic` e `compilemessages`.

  Use `-SkipInstall` para pular o pip.
- `run.ps1 up` sobe três processos separados: o Mailpit, o servidor web (`runserver` em `127.0.0.1:8001`) e o agendador (`manage.py run_scheduler`). Os logs ficam em `runtime/logs/` e os PIDs em `runtime/pids/`.
- `run.ps1 down` derruba os três, junto com os processos filhos.

Endereços:

| Serviço | Endereço |
| --- | --- |
| Horilla | http://127.0.0.1:8001/ |
| Mailpit (interface) | http://127.0.0.1:8025/ |
| Mailpit (SMTP) | 127.0.0.1:1025 |

## Primeiro acesso

1. Na tela de login, clique em **Initialize Database** e informe o `DB_INIT_PASSWORD` do `docker/.env`.
2. Crie o administrador com dados fictícios e a empresa fictícia. Departamento e cargo podem ser pulados.
3. Para usar a interface em português: Configurações > System Preferences > Languages, adicione **Português (Brasil)** e salve. O seletor de idioma (ícone de globo) só aparece com dois ou mais idiomas habilitados.

## Dados fictícios (F3)

Depois do primeiro acesso, para encher o Horilla com cerca de 300 pessoas fictícias, ponto, licenças, recrutamento, desempenho, ativos e chamados:

```powershell
powershell -ExecutionPolicy Bypass -File tools\horilla\docker\load-data.ps1
```

O script para os serviços, faz backup do banco em `runtime/db/backups/`, carrega e sobe tudo de novo. A primeira carga leva cerca de 8 min. Detalhes e o que o Horilla não tem onde guardar: [data/loaders/horilla/README.md](../../../data/loaders/horilla/README.md).

## Modo online (avaliação pelo time)

Para o time de RH abrir o Horilla de outro computador, sem abrir porta nenhuma:

```powershell
powershell -ExecutionPolicy Bypass -File tools\horilla\docker\online.ps1 up
```

O script:

1. baixa o `cloudflared` oficial (versão fixa, com SHA256 conferido) para `runtime/bin/`;
2. prepara o login de avaliação (`online_user.py`):
   - usa a pessoa fictícia que dirige a área de Pessoas, com usuário `avaliacao` e acesso de superusuário;
   - gera a senha na primeira vez e grava em `HORILLA_EVAL_PASSWORD` no `docker/.env`;
   - não pede troca de senha no primeiro acesso, para um colega não trocar a senha de todos;
3. reinicia o Horilla em modo online;
4. abre o túnel e mostra o link `https://…trycloudflare.com` quando ele já responde.

O modo online liga as travas de produção que o próprio upstream já tem e confia só no `cloudflared` local como proxy:

- `DEBUG=False`: sem página de erro com detalhes, com cookies `Secure` e só os hosts do túnel;
- o IP real de quem acessa vale para o bloqueio de login (10 tentativas erradas por usuário e IP, 10 min de espera).

Para compartilhar, mande o link, o usuário e a senha. A senha fica no `.env`; não a coloque no git nem em chat aberto.

- **O link muda a cada `up`.** Para um endereço fixo, crie um túnel em Zero Trust > Networks > Tunnels, aponte o hostname público para `http://127.0.0.1:8001` e preencha `CLOUDFLARE_TUNNEL_TOKEN` e `HORILLA_PUBLIC_HOST` no `.env`. O `online.ps1` passa a usar esse túnel.
- **Só funciona com este computador ligado.** O túnel e o Horilla rodam aqui.
- **Enquanto está online, entre pelo link https.** Com os cookies `Secure`, o login por `http://127.0.0.1:8001` pode não funcionar.
- **Para voltar ao modo local:** `online.ps1 down`. Para ver o estado e o link: `online.ps1 status`.
- **Se alguém bagunçar os dados**, rode o `load-data.ps1` ou volte um backup de `runtime/db/backups/`. Tudo é fictício.
- **Se o login travar** por senhas erradas: espere 10 min.
- **Use sempre um PowerShell comum, nunca "Executar como administrador".** O que sobe como administrador só pode ser parado como administrador. O `down` e o `up` param com uma mensagem dizendo qual PID sobrou, em vez de deixar um Horilla antigo segurando a porta 8001 e servindo um link velho. Para sair dessa situação, num PowerShell como administrador, rode `Stop-Process -Id <PID> -Force`, ou reinicie o computador.
- **Se o link abre em outro computador e não neste**, rode `ipconfig /flushdns`. O `up` testa o link novo direto nos servidores da Cloudflare, sem consultar o DNS do computador, e limpa o cache no fim. Ainda assim, um teste feito antes de o link existir deixa o "não existe" guardado por alguns minutos.

## Arquivos

| Arquivo | Para que serve |
| --- | --- |
| `.env.example` | Modelo das variáveis. O `.env` gerado fica fora do git. |
| `native_settings.py` | Settings próprios (via `DJANGO_SETTINGS_MODULE`). Carregam os settings oficiais e redirecionam para `runtime/` o que o upstream fixa dentro do código: `STATIC_ROOT`, `MEDIA_ROOT` e `LOCALE_PATHS`. Também definem o SMTP do Mailpit e o modo de transação do SQLite. |
| `_common.ps1` | Funções compartilhadas: lê o `.env`, exporta as variáveis (com `PYTHONDONTWRITEBYTECODE=1`) e roda o `manage.py` com o diretório de trabalho em `runtime/`. |
| `load-data.ps1` | Carga dos dados fictícios (F3). Ver acima. |
| `online.ps1`, `online_user.py` | Modo online por túnel da Cloudflare e login de avaliação. Ver acima. |
| `setup.ps1`, `run.ps1` | Ver acima. O `setup.ps1` também copia e compila o catálogo pt-BR próprio e aplica a tradução dos tours, ambos de `tools/horilla/custom/` (spike S14). |

Tudo o que é gerado (banco SQLite, mídia, staticfiles, traduções compiladas, logs, PIDs, binário e base do Mailpit) fica em `tools/horilla/runtime/`, ignorado pelo git.

## Como o Horilla lê a configuração

- O Horilla só lê `upstream/.env`, e o ambiente do processo tem prioridade sobre esse arquivo. Por isso os scripts exportam as variáveis de `docker/.env` em vez de criar `upstream/.env`.
- Banco: sem `DATABASE_URL`, valem `DB_ENGINE` e `DB_NAME` (SQLite em `runtime/db/`). Com `REDIS_URL` vazio, o cache fica em memória.
- E-mail: o Horilla usa primeiro o servidor cadastrado em Configurações > Servidor de e-mail. Sem cadastro, usa `EMAIL_HOST`/`EMAIL_PORT` dos settings, que aqui apontam para o Mailpit.

## Recomeçar do zero

Pare tudo com `run.ps1 down` e apague `tools/horilla/runtime/db/` (o banco é fictício e descartável). Depois rode `setup.ps1 -SkipInstall` e faça de novo o primeiro acesso.
