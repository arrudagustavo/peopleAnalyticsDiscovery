# Versões fixadas dos upstreams

Levantado em 03/12/2026, na Fase 1. Cada upstream entra como submodule shallow, fixado no commit de uma tag. O código em `upstream/` nunca é editado; personalização vai em `custom/`.

| Componente | Submodule | Repositório | Tag | SHA do commit | Data do commit | Branch de origem | Licença |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Horilla | `tools/horilla/upstream` | [horilla-opensource/horilla](https://github.com/horilla-opensource/horilla) | `2.4.0` | `6c15617b8297b7a6775daa6c29aefcc48b1eb29f` | 2026-11-10 | `2.0` | LGPL-2.1 ([LICENSE](https://github.com/horilla-opensource/horilla/blob/6c15617b8297b7a6775daa6c29aefcc48b1eb29f/LICENSE)) |
| frappe_docker | `tools/frappe-hrms/upstream/frappe_docker` | [frappe/frappe_docker](https://github.com/frappe/frappe_docker) | `v4.3.1` | `4f015457e258243935982b7148a550f62936e867` | 2026-11-30 | `main` | MIT ([LICENSE](https://github.com/frappe/frappe_docker/blob/4f015457e258243935982b7148a550f62936e867/LICENSE)) |
| Frappe Framework | `tools/frappe-hrms/upstream/frappe` | [frappe/frappe](https://github.com/frappe/frappe) | `v16.62.2` | `5cd95b920cbf849abe4064a8f83b882d2f9f4ff2` | 2026-12-03 | `version-16` | MIT ([LICENSE](https://github.com/frappe/frappe/blob/5cd95b920cbf849abe4064a8f83b882d2f9f4ff2/LICENSE)) |
| ERPNext | `tools/frappe-hrms/upstream/erpnext` | [frappe/erpnext](https://github.com/frappe/erpnext) | `v16.62.0` | `76df2a3f07707d8741862b28f2dfa18078763580` | 2026-12-02 | `version-16` | GPL-3.0 ([license.txt](https://github.com/frappe/erpnext/blob/76df2a3f07707d8741862b28f2dfa18078763580/license.txt)) |
| Frappe HRMS | `tools/frappe-hrms/upstream/hrms` | [frappe/hrms](https://github.com/frappe/hrms) | `v16.60.2` | `81ab63c79fcbc8e0129dd24b9d25c75d9302bafd` | 2026-12-03 | `version-16` | GPL-3.0 ([license.txt](https://github.com/frappe/hrms/blob/81ab63c79fcbc8e0129dd24b9d25c75d9302bafd/license.txt)) |

As licenças foram lidas nos próprios arquivos de cada submodule, na tag fixada, e batem com o que a API do GitHub informa.

## Por que estas versões

- **Horilla**: `2.4.0` é a tag estável mais recente, e no dia do levantamento ela apontava para a mesma ponta da branch `2.0` que o SPEC cita.
- **Frappe, ERPNext e HRMS**: a linha estável atual é a 16. As três tags escolhidas são as mais recentes sem sufixo beta/rc, e no dia do levantamento cada uma era exatamente a ponta da branch `version-16` do seu repositório. Isso responde à pergunta em aberto da seção 11 do SPEC sobre qual versão fixar.
- **Alinhamento conferido no código**: o `pyproject.toml` do HRMS v16.60.2 exige `frappe >=16.60.0,<17.0.0` e `erpnext >=16.50.0,<17.0.0`; o do ERPNext v16.62.0 exige `frappe >=16.60.0,<17.0.0`. As três versões fixadas satisfazem essas faixas.
- **frappe_docker**: `v4.3.1` é a tag mais recente. A `main` já tinha 25 commits a mais; preferimos a tag pela reprodutibilidade.

## Pontos de atenção para a Fase 2

- O frappe v16 pede **Python 3.14** (`requires-python = ">=3.14,<3.15"`). Isso só importa se o bench rodar fora de container.
- A imagem pronta do frappe_docker v4.3.1 é `frappe/erpnext:v16.61.0` e não traz o HRMS. Para usar exatamente as versões acima, a Fase 2 precisa construir uma imagem própria com `apps.json` e `FRAPPE_BRANCH` apontando para essas tags.
- O `hrms/docker` do upstream não respeita a fixação: usa `frappe/bench:latest` e roda `bench get-app erpnext` e `bench get-app hrms` sem versão. Ver [upstream-facts.md](upstream-facts.md).
- A tag do frappe e a do HRMS saíram no dia do levantamento. Se a Fase 2 achar alguma quebra, a alternativa é recuar para a tag anterior da mesma linha 16 e registrar aqui.

## Licenças: o que isso significa

- **GPL-3.0** (ERPNext e HRMS): se o código for alterado e distribuído, o código alterado também tem de ser distribuído sob GPL-3.0. Uso interno sem distribuir costuma não disparar essa obrigação.
- **LGPL-2.1** (Horilla): parecida, mas mais branda para o código que só usa a biblioteca sem modificá-la.
- **MIT** (frappe e frappe_docker): permissiva.

Isto é só um registro técnico. Qualquer decisão de adoção precisa da validação do jurídico (seção 3 do SPEC).

## Como clonar e atualizar

Clonar com os submodules:

```bash
git clone --recurse-submodules <url-deste-repositorio>
```

Num clone que já existe:

```bash
git submodule update --init --recursive
```

Os submodules estão marcados `shallow = true` no `.gitmodules`, então só o commit fixado é baixado. No Windows, se algum checkout falhar por caminho longo, rode `git config core.longpaths true` no repositório.

Para trocar uma versão (sempre numa branch e num PR próprios):

```bash
git -C <submodule> fetch --depth 1 origin tag <nova-tag>
git -C <submodule> checkout <nova-tag>
git add <submodule>
```

Depois atualize a tabela acima com a tag, o SHA e a data, e no caso do Frappe confira de novo as faixas de `frappe-dependencies` nos `pyproject.toml`.
