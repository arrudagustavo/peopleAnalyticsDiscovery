# SPEC: discovery de ferramentas open source de RH (Horilla x Frappe HRMS)

Versão pública de 02/12/2026. Só dados fictícios. Nada interno entra neste repositório.

## 1. Objetivo e contexto

Este discovery responde uma pergunta: entre Horilla e Frappe HRMS, qual exige menos personalização para cobrir as necessidades de um RH que hoje opera com planilhas, e-mails e sistemas que não conversam entre si?

A decisão entre adotar uma solução open source ou evoluir o sistema de folha já em uso é posterior e depende do mapa de funcionalidades que o RH ainda vai produzir. Até lá, as duas ferramentas sobem lado a lado, recebem dados fictícios, passam por cenários de teste e têm o esforço de adaptação medido.

Entregável final: um relatório comparativo com a recomendação e o esforço por lacuna.

Fora do escopo: dados reais, integração com sistemas corporativos, SSO corporativo, deploy fora da máquina local (o túnel de avaliação da seção 2 é a única exceção), folha de pagamento e qualquer decisão de compra. A folha do Horilla recebeu dados fictícios a pedido do mantenedor, só para o time do RH ver o módulo preenchido na avaliação; ela não entra na matriz nem na comparação.

## 2. Premissas e guardrails

- Só dados fictícios, gerados por script (Faker pt_BR, seed fixa).
- O repositório é público para que mais pessoas possam testar. Nada interno entra: sem nomes de pessoas, dados da empresa ou do RH em arquivos, commits, issues e PRs.
- Tudo roda local, com portas ligadas só em 127.0.0.1 e sem exposição externa. Exceção decidida pelo mantenedor em 03/12/2026: para o time de RH avaliar o Horilla com os dados fictícios, o `online.ps1` publica a instância local por um túnel da Cloudflare, com o login do próprio Horilla como barreira. O servidor continua só em 127.0.0.1, e o túnel sai daqui para a Cloudflare, sem porta aberta (ver [tools/horilla/docker/README.md](tools/horilla/docker/README.md#modo-online-avaliação-pelo-time)). Docker e WSL2 não são pré-requisito geral: o Horilla roda nativo no Windows (Python, SQLite e Mailpit, ver [docs/runbook-horilla.md](docs/runbook-horilla.md)), e o ambiente do Frappe HRMS (Docker com WSL2 ou Codespaces) será decidido na F2b.
- Nenhum segredo no git: `.env` ignorado, só `.env.example`. Senhas de admin são locais e descartáveis.
- Cada ferramenta isolada: pasta, ambiente (venv ou compose), banco, dados e portas próprios. Nada compartilhado entre elas.
- Personalizar só o que um cenário exige, em branch própria, registrando tipo (configuração, low-code ou código) e horas. O objetivo é medir esforço, não melhorar a ferramenta.
- Antes de apagar histórico, fazer force-push, mudar a visibilidade do repo, usar algo que pareça dado real ou instalar serviço fora do escopo, parar e perguntar.

## 3. As duas ferramentas

Os dados abaixo vieram do README oficial do Frappe HRMS e de páginas de terceiros sobre o Horilla, levantados em 02/12/2026. Os itens que estavam marcados "confirmar" foram verificados no código na Fase 1 (03/12/2026). A evidência de cada um, com link para o arquivo na tag fixada, está em [docs/upstream-facts.md](docs/upstream-facts.md), e as versões em [docs/versions.md](docs/versions.md). O que depende da instância rodando fica para a Fase 2.

| Item | Horilla | Frappe HRMS |
| --- | --- | --- |
| Repositório | horilla-opensource/horilla, tag `2.4.0` (branch 2.0) | [frappe/hrms](https://github.com/frappe/hrms) `v16.60.2`, com frappe `v16.62.2` e erpnext `v16.62.0` |
| Licença | LGPL-2.1, confirmada no arquivo LICENSE | GPL-3.0, confirmada no license.txt (ERPNext também GPL-3.0; frappe MIT) |
| Stack | Django 5.2, Python 3.12, Gunicorn, PostgreSQL 16 e Redis 7, confirmados no código | Frappe Framework (Python 3.14 e JavaScript), Vue 3 no app do colaborador; banco MariaDB (confirmado nos composes), Redis |
| Dependências | Nenhuma além do próprio app | Exige ERPNext, confirmado no código: `required_apps = ["frappe/erpnext"]` no `hooks.py` |
| Subir local | `docker compose up` sobe sem `.env` (variáveis de dev no próprio compose); `.env.dist` só é exigido em produção. O compose publica a 8000 em todas as interfaces, então a F2 usa compose próprio | `hrms/docker` sobe em localhost:8000, mas usa `bench:latest` e `get-app` sem versão, então não respeita a fixação. Na F2: frappe_docker com imagem própria (`apps.json`) |
| Módulos citados | Recrutamento, onboarding, offboarding, presença, férias, folha e performance, confirmados como apps Django | Onboarding, promoções, transferências, entrevista de saída, férias e presença, avaliações, folha e aprovações multinível. Recrutamento (Job Opening, Job Applicant, Interview) e organograma existem no código, confirmados |
| API | DRF com JWT em `/api/` e `/api/v1/`, cobrindo employee, recruitment, onboarding, offboarding, pms, payroll e outros; cobertura de S05 e S07 na F4 | REST do framework em `/api/resource/<doctype>`, cobrindo qualquer doctype de RH; autenticação por token (api_key:api_secret), OAuth ou sessão |
| Português do Brasil | `pt-br` disponível, cerca de 91% traduzido; na tela (F2), a maior parte fica em português depois de habilitar o idioma em Configurações; os gráficos dos dashboards e o tour inicial ficam em inglês ([runbook](docs/runbook-horilla.md#pt-br-na-tela)) | `pt_BR.po` nos três apps: HRMS cerca de 98%, ERPNext 87% e frappe 73%; tela na F2 |

Pontos de atenção:

- Versionar com cuidado. Há relatos de quebra ao misturar HRMS de uma versão com ERPNext de outra. Fixar frappe, erpnext e hrms na mesma branch de versão e registrar os SHAs.
- Licença. GPL-3.0 e LGPL-2.1 afetam como o código pode ser alterado e distribuído. Para uso interno costuma ser simples, mas confirmar com o jurídico antes de qualquer decisão.

## 4. Estrutura do repositório

O código original de cada ferramenta entra como submodule apontando para uma tag fixa, e as alterações ficam só em `custom/`. Assim o tamanho do diff em `custom/` mede objetivamente quanta personalização cada ferramenta pede.

```
peopleAnalyticsDiscovery/
├── README.md
├── SPEC.md                   # este documento
├── CLAUDE.md                 # regras para o Claude Code
├── .gitignore                # .env, volumes, dumps, data/out
├── tools/
│   ├── horilla/
│   │   ├── upstream/         # submodule: horilla-opensource/horilla (tag fixada)
│   │   ├── docker/           # setup.ps1, run.ps1, .env.example (roda nativo, sem Docker)
│   │   └── custom/           # nossas alterações (app Django ou patches)
│   └── frappe-hrms/
│       ├── upstream/         # 4 submodules: frappe_docker, frappe, erpnext, hrms (versões alinhadas)
│       ├── docker/           # compose.yml, .env.example, scripts de subida
│       └── custom/           # app Frappe próprio, sem tocar no core
├── data/
│   ├── generator/            # gerador de dados fictícios (Python, seed fixa)
│   └── out/                  # CSV e JSON gerados (fora do git)
├── scenarios/
│   └── S01-onboarding-alertas/   # um por cenário: README.md, run.md, result.md
├── evaluation/
│   ├── matrix.csv            # cobertura, horas e notas por cenário e ferramenta
│   ├── gaps.md               # lacunas e esforço de cada uma
│   └── evidence/             # prints, logs, saídas de comandos
├── security/                 # checklists e resultados de scans
└── docs/                     # decisões (ADR), runbook, relatório final
```

Portas locais: Horilla em 127.0.0.1:8001 e Frappe HRMS em 127.0.0.1:8002. E-mails de teste (alertas de onboarding) caem num Mailpit local em cada stack, sem saída para a internet.

No Frappe HRMS, personalizar significa criar um app próprio em `custom/` (doctypes, campos e fluxos), nunca editar o core. No Horilla, preferir um app Django ou patches versionados, pelo mesmo motivo: o upgrade de versão não pode quebrar o que for feito.

## 5. Fases e portões

Sete fases e dois portões de decisão, com a segurança correndo em paralelo aos cenários. A F2 foi dividida: a F2 sobe só o Horilla, e a F2b (Frappe HRMS) fica adiada até a escolha do ambiente. O G1 (depois da F2 e da F2b) confirma que as duas ferramentas rodam e aceitam dados.

Regra de justiça: o Frappe HRMS entra mais tarde, mas passa pelos mesmos cenários (S01 a S14), com o mesmo tempo limite por cenário, a mesma escala de cobertura e o mesmo registro de horas em `evaluation/`. O tempo gasto para subir cada ferramenta conta em "Custo de operar" para as duas. Nenhum resultado do Horilla é comparado antes de o Frappe HRMS passar pelo mesmo cenário. O G2 (depois da F4) confirma a cobertura de fábrica e decide quem recebe spikes de personalização: se uma ferramenta reprovar em S12 ou S13 no G2, ela sai dos spikes.

| Fase | Quem | Entregável | Critério de aceite |
| --- | --- | --- | --- |
| F0 Preparação | Mantenedor | Repositório vazio, token com acesso só a este repositório, Python 3.12 a 3.14 e o `CLAUDE.md` no lugar | O Claude Code consegue clonar e dar push no repositório. Docker com WSL2 só se a F2b escolher esse caminho |
| F1 Esqueleto e versões | Claude Code | Estrutura de pastas, submodules fixados, licenças e SHAs registrados, fatos da seção 3 confirmados | Clone limpo reproduz a estrutura e `docs/versions.md` está preenchido |
| F2 Horilla no ar | Claude Code | Horilla nativo no Windows (venv, SQLite, sem Redis), com Mailpit, `setup.ps1` e `run.ps1` | Login no Horilla, porta 8001 só em 127.0.0.1, e-mail de teste no Mailpit, tempo de setup e problemas em `docs/runbook-horilla.md` |
| F2b Frappe HRMS no ar (adiada) | Claude Code | Frappe HRMS isolado, com as versões de `docs/versions.md`, um comando para subir e Mailpit; ambiente (Docker com WSL2 ou Codespaces) decidido no início da fase | Login, porta 8002 só em 127.0.0.1, telemetria desligada e tempo de setup registrado |
| F3 Dados fictícios | Claude Code | Gerador, carga nas duas e casos de borda | Mesmos dados lógicos nas duas e a mesma seed gera o mesmo conjunto |
| F4 Cenários de fábrica | Claude Code, validado pelo mantenedor | S01 a S14 executados sem customizar | `result.md` de cada cenário com classe de cobertura e evidência |
| F5 Spikes de personalização | Claude Code | Menor adaptação possível para cada lacuna de prioridade alta, em `custom/` | Horas e diff de cada lacuna em `evaluation/gaps.md` |
| F6 Segurança | Claude Code | Scans e checklist da seção 9, em paralelo a F4 e F5 | `security/<ferramenta>.md` com achados e horas de mitigação |
| F7 Relatório | Claude Code e mantenedor | Matriz fechada e relatório com a recomendação | Todos os itens da definição de pronto marcados |

## 6. Cenários de teste

São 14 cenários, cada um ligado a uma necessidade típica de um RH que opera em planilhas. Eles são hipóteses até o RH entregar o mapa de funcionalidades: quando ele chegar, a lista é revisada antes da Fase 4.

| ID | Necessidade | O que testar | Critério de aceite | Prioridade |
| --- | --- | --- | --- | --- |
| S01 | Novos colaboradores são acompanhados em planilha, sem aviso automático ao gestor aos 30 e 45 dias | Admitir um colaborador fictício e configurar lembretes de 30 e 45 dias ao gestor | O gestor recebe o aviso no Mailpit na data certa, sem planilha | Alta |
| S02 | Admissão, equipamentos, documentação e convite de integração rodam em planilhas separadas | Checklist de admissão com tarefas por área (RH, TI, DP), responsável e prazo | Cada área vê só as suas tarefas e o status aparece num painel | Alta |
| S03 | O mapa de posições orçado não bate com o quadro de lotação real | Cadastrar a estrutura orçada por diretoria e comparar com os cargos ocupados | Relatório de vagas orçadas, ocupadas e abertas por área | Alta |
| S04 | Mudanças de vaga acontecem sem fluxo de aprovação nem registro | Pedir a troca de uma posição por outra, com justificativa e aprovação em dois níveis | Histórico com quem pediu, quem aprovou, quando e por quê, consultável depois | Alta |
| S05 | O código da vaga no sistema de recrutamento fica numa anotação de planilha | Criar vaga com código externo e vínculo com a posição orçada | Campo nativo ou personalizado; busca da vaga pelo código | Média |
| S06 | O recrutamento tem dados básicos, sem acompanhamento consolidado | Funil de candidatos por etapa e tempo médio de fechamento | Relatório nativo ou lacuna registrada | Média |
| S07 | Admissões, desligamentos, readmissões e mudança de CLT para PJ exigem tratamento manual; cargo errado distorce os relatórios | Registrar admissão, desligamento, recontratação e mudança de modalidade, com cargo correto | Histórico completo por pessoa e contagem de cargos correta | Alta |
| S08 | Depois da saída, o RH perde a pessoa de vista | Fluxo de desligamento com entrevista de saída e checklist | Fluxo completo e dados da entrevista disponíveis para análise | Média |
| S09 | Metas, notas e avanços de desenvolvimento são lançados à mão e difíceis de exportar | Ciclo de avaliação com metas, notas e feedback do gestor, mais exportação | Ciclo completo e exportação estruturada (CSV ou XLSX) | Alta |
| S10 | Indicadores são montados em planilha após o fechamento mensal | Headcount por área, admissões, desligamentos e turnover a partir dos dados fictícios | Painéis ou relatórios nativos; senão, lacuna e caminho de exportação ou API | Alta |
| S11 | A pesquisa de clima entrega base bruta, com comentários abertos | Importar um CSV fictício de notas e comentários | Importação possível por tela ou API; a análise de sentimento fica fora do escopo | Baixa |
| S12 | Planilhas expõem salários | Perfis de RH, BP, gestor e colaborador, com salário oculto de quem não deve ver | Gestor não vê salário fora do seu time; acessos auditados | Alta |
| S13 | O cadastro entre o sistema de recrutamento e o de folha é manual e gera inconsistências | Criar colaborador e vaga por API com payload fictício, como se viesse do sistema de recrutamento, e ler de volta | API autenticada que cobre os campos de S05 e S07 | Alta |
| S14 | A operação é brasileira: CLT, PJ, 13º, férias e feriados | Interface em português, tipos de contrato CLT e PJ, feriados nacionais e estaduais | Lista do que está traduzido ou configurável e do que exige código | Média |

## 7. Dados fictícios

Um único gerador alimenta as duas ferramentas, para a comparação partir dos mesmos fatos. Ele não lê nenhum arquivo externo: tudo sai de regras e de uma seed fixa, então qualquer pessoa reproduz o mesmo conjunto.

- Volume inicial: cerca de 250 colaboradores, 6 diretorias, 25 áreas e três níveis (diretor, coordenador, analista ou especialista). Ajustável por parâmetro.
- Histórico de 24 meses com admissões, desligamentos, readmissões, promoções e mudanças de CLT para PJ.
- Nomes de Faker pt_BR, e-mails em `@example.test`, CPF sempre ausente ou inválido de propósito, salários sorteados em faixas inventadas.
- Áreas com nomes genéricos. Nenhuma pessoa ou empresa real aparece.
- Datas relativas ao dia da carga, para que haja gente com 20, 30 e 45 dias de casa e os alertas de S01 disparem.
- Casos de borda de propósito, para reproduzir a bagunça de um RH em planilhas: especialista cadastrado como diretor, código de vaga externo duplicado, posição orçada diferente da ocupada, gestor sem equipe, desligado que reaparece.
- Só o gerador e a seed vão para o git. Os arquivos gerados ficam em `data/out/`, ignorados.

## 8. Matriz de decisão

A ferramenta mais aderente é a que soma menos horas de personalização, ponderadas pela prioridade dos cenários (Alta × 3, Média × 2, Baixa × 1). Cada cenário, em cada ferramenta, recebe uma classe de cobertura, as horas gastas e a evidência.

| Classe | Significado |
| --- | --- |
| 0. Nativo | Funciona de fábrica, sem ajuste |
| 1. Configuração | Resolve com tela de administração, sem código |
| 2. Personalização leve | Campo, fluxo ou regra criados por low-code ou extensão oficial |
| 3. Código | Exige desenvolvimento em `custom/` |
| 4. Não atende | Fora do alcance ou exige mexer no core |

O esforço vem de um spike com tempo limitado (2 horas por lacuna de prioridade alta), mais o tamanho do diff em `custom/`. Se o spike não fechar no prazo, a lacuna entra com a estimativa feita e a marca "não validada".

A nota final combina cinco critérios. Os pesos são uma proposta, a ajustar antes da Fase 4.

| Critério | Peso proposto | Como medir |
| --- | --- | --- |
| Esforço ponderado de personalização | 50% | Horas por cenário × peso da prioridade, mais o diff em `custom/` |
| Risco de manutenção | 15% | Quantas alterações tocam o core e quanto custam num upgrade de versão |
| Segurança e permissões | 15% | Resultado de S12 e da revisão de segurança |
| API e integração | 10% | Resultado de S13 e S10 |
| Custo de operar | 10% | Tempo para subir, número de serviços e passos manuais |

Critérios eliminatórios: S12 ou S13 classe 4 em qualquer ferramenta tira essa ferramenta da disputa, porque salário exposto e cadastro manual são justamente as dores centrais. A comparação é justa quando as duas passam pelos mesmos cenários, no mesmo tempo limite e com o mesmo critério de cobertura.

## 9. Segurança

A revisão responde se dá para operar dado de RH sensível em cada ferramenta e quanto custa fechar as brechas. Não é um pentest. Qualquer suspeita sobre uma das ferramentas vira evidência medida nas duas, sem supor o resultado.

- Dependências: varrer as imagens com Trivy e as bibliotecas Python e JavaScript com `pip-audit` e `npm audit`, registrando severidade e se há correção disponível.
- Configuração padrão: DEBUG, SECRET_KEY, ALLOWED_HOSTS, senhas de admin padrão, cabeçalhos de segurança, upload de arquivos e portas expostas.
- Acesso: permissões por papel e por campo (salário), log de auditoria, dupla autenticação e opções de SSO (OIDC ou SAML).
- Histórico do projeto: avisos de segurança abertos, frequência de releases e tempo para corrigir falhas.
- Dados: como habilitar criptografia em repouso e em trânsito, e como fazer backup e restaurar.
- Segredos: rodar `gitleaks` no repositório para garantir que nada sensível entrou no histórico.

O resultado de cada ferramenta fica em `security/<ferramenta>.md`, com achados por severidade e horas estimadas de mitigação. Essas horas alimentam a matriz.

## 10. Como trabalhar

O mantenedor decide e aprova; o Claude Code executa uma fase por vez e deixa tudo registrado no repositório. As regras de trabalho estão em [CLAUDE.md](CLAUDE.md).

- Uma branch por fase (`phase/01-esqueleto`, `phase/02-ambientes` e assim por diante) e um pull request por fase, com o checklist de aceite na descrição. Depois da Fase 0, nada vai direto na `main`.
- Commits curtos no padrão convencional (`feat:`, `docs:`, `chore:`), sem segredos e sem dados gerados.
- Cada cenário tem três arquivos: `README.md` (objetivo), `run.md` (passos executados) e `result.md` (classe de cobertura, horas e evidência).
- Toda lacuna entra em `evaluation/gaps.md` com horas e o link para o diff em `custom/`.
- O Claude Code pausa e pede aprovação quando: uma customização precisa alterar o core, um spike passa de duas vezes a estimativa, uma ferramenta pede dado real ou credencial, ou surge serviço externo fora do escopo.

## 11. Riscos e pontos em aberto

| Risco | Impacto | Mitigação |
| --- | --- | --- |
| O RH ainda não entregou o mapa de funcionalidades e a jornada do colaborador | Os 14 cenários podem mudar | Tratar os cenários como hipóteses, revisar antes da Fase 4 e manter a matriz parametrizada por cenário |
| O Frappe HRMS exige ERPNext e versões alinhadas | Subir pode ser lento ou quebrar | Fixar as três versões na mesma branch, limitar o setup a um dia e contar o custo em "Custo de operar" |
| Dados fictícios não reproduzem a bagunça real | A cobertura parece melhor do que é | Incluir os casos de borda propositais; qualquer teste com amostra anonimizada fica fora deste discovery e exige aprovação de segurança |
| Comparar com esforço desigual | Vencedor injusto | Mesmo tempo limite por cenário, mesma escala de cobertura, horas sempre registradas |
| Vontade de "fazer funcionar" esconde lacunas | Esforço subestimado | Regra no `CLAUDE.md`: lacuna registrada vale mais que gambiarra |
| Licenças GPL-3.0 e LGPL-2.1 | Restrições a alterar e distribuir | Registrar no relatório e validar com o jurídico antes da decisão |
| O sistema de folha atual seguir como fonte oficial | O open source vira só camada de processo | Deixar claro no relatório o que seria dado mestre em cada sistema |

Perguntas em aberto:

- Qual ambiente o Frappe HRMS vai usar na F2b: Docker com WSL2 na máquina do mantenedor ou Codespaces?
- ~~Qual versão do Frappe, ERPNext e HRMS será fixada?~~ Respondida na Fase 1: linha 16 (frappe `v16.62.2`, erpnext `v16.62.0`, hrms `v16.60.2`), ver [docs/versions.md](docs/versions.md).
- Quem do RH valida os cenários e quando?

## 12. Definição de pronto

O discovery termina quando todos os itens abaixo estão marcados.

- [ ] As duas ferramentas isoladas neste repositório, com versões fixadas (SHAs em `docs/versions.md`)
- [ ] Cada ferramenta sobe com um comando e está documentada no README
- [ ] Dados fictícios carregados nas duas, a partir da mesma seed
- [ ] Os 14 cenários executados nas duas, com classe de cobertura, horas e evidência
- [ ] Matriz preenchida e relatório com a recomendação: qual exige menos personalização e quais lacunas ficam
- [ ] Revisão de segurança das duas, com achados e horas de mitigação
- [ ] Nenhum dado real e nenhum segredo no histórico (`gitleaks` limpo)
