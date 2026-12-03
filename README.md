# peopleAnalyticsDiscovery

Discovery para comparar duas ferramentas open source de RH, o **Horilla** e o **Frappe HRMS**, e descobrir qual exige menos personalização para cobrir as necessidades de um RH que hoje opera com planilhas e sistemas desconectados.

> Estudo local, só com dados fictícios. Este repositório é público: nada interno (nomes de pessoas, dados da empresa ou do RH) entra aqui.

## Onde começar

- [SPEC.md](SPEC.md): o plano completo, com fases, cenários de teste e critérios de decisão.
- [CLAUDE.md](CLAUDE.md): as regras de trabalho para o Claude Code neste repositório.

## Estado atual

Fase 1 (esqueleto e versões). O código das duas ferramentas está em `tools/<nome>/upstream/`, como submodules fixados em tags. Versões, SHAs e licenças estão em [docs/versions.md](docs/versions.md), e os fatos conferidos no código em [docs/upstream-facts.md](docs/upstream-facts.md). Ainda não há comando para subir as ferramentas; isso chega na Fase 2.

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
