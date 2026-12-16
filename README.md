# peopleAnalyticsDiscovery

Discovery para comparar duas ferramentas open source de RH, o **Horilla** e o **Frappe HRMS**, e descobrir qual exige menos personalização para cobrir as necessidades de um RH que hoje opera com planilhas e sistemas desconectados.

> Estudo local, só com dados fictícios. Este repositório é público: nada interno (nomes de pessoas, dados da empresa ou do RH) entra aqui.

## Onde começar

- [SPEC.md](SPEC.md): o plano completo, com fases, cenários de teste e critérios de decisão.
- [CLAUDE.md](CLAUDE.md): as regras de trabalho para o Claude Code neste repositório.

## Estado atual

Fase 3 (dados fictícios). O código das duas ferramentas está em `tools/<nome>/upstream/`, como submodules fixados em tags. Versões, SHAs e licenças estão em [docs/versions.md](docs/versions.md), e os fatos conferidos no código em [docs/upstream-facts.md](docs/upstream-facts.md).

- **Horilla:** roda nativo no Windows, sem Docker (Python 3.12 a 3.14, SQLite e Mailpit). Para subir, veja [tools/horilla/docker/README.md](tools/horilla/docker/README.md); o passo a passo e os problemas estão em [docs/runbook-horilla.md](docs/runbook-horilla.md).
- **Dados fictícios:** o [gerador](data/generator/README.md) cria uma empresa fictícia com cerca de 300 pessoas, sempre igual para a mesma seed. O [carregador do Horilla](data/loaders/horilla/README.md) grava tudo pelo ORM do próprio Horilla, para os painéis terem números. A folha de pagamento também foi preenchida, só como demonstração: ela fica fora da comparação.
- **Avaliação pelo time:** o `online.ps1` publica o Horilla local por um túnel da Cloudflare, com um login de avaliação (ver [tools/horilla/docker/README.md](tools/horilla/docker/README.md#modo-online-avaliação-pelo-time)).
- **Frappe HRMS:** adiado para a F2b; o ambiente (Docker com WSL2 ou Codespaces) ainda será decidido. O carregador do Frappe entra junto, lendo o mesmo `dados.json`.

Para clonar com os submodules:

```bash
git clone --recurse-submodules <url-deste-repositorio>
```

Num clone que já existe: `git submodule update --init --recursive`.

## Estrutura

- `tools/horilla/` e `tools/frappe-hrms/`: `upstream/` (submodules, nunca editados), `docker/` (como subir) e `custom/` (toda personalização).
- `data/generator/`: gerador de dados fictícios; a saída em `data/out/` fica fora do git.
- `scenarios/S01-…` a `S14-…`: um por cenário, com `README.md`, `run.md` e `result.md`.
- `evaluation/`: matriz de decisão, lacunas e evidências.
- `security/`: revisão de segurança de cada ferramenta.
- `docs/`: versões, decisões e o relatório final.

## O que este repositório não é

Não é um sistema pronto para uso, não contém dados reais e não substitui nenhum sistema de RH em operação.
