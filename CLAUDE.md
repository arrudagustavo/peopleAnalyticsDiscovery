# peopleAnalyticsDiscovery: regras para o Claude Code

## O que é este projeto

Discovery para comparar Horilla e Frappe HRMS e descobrir qual exige menos personalização
para um sistema de RH. É estudo local. A SPEC completa está em SPEC.md.

## Regras inegociáveis

- Use somente dados fictícios gerados por data/generator. Nunca dados reais de RH.
- O repo é público: nunca escreva nomes de pessoas, nomes internos da empresa nem informação do RH em arquivos, commits, issues ou PRs.
- Não commite segredos, .env, dumps nem data/out. Se achar algo assim, pare e avise.
- Cada ferramenta vive isolada em tools/<nome>. Não compartilhe rede, volume ou porta.
- Portas só em 127.0.0.1: Horilla 8001, Frappe HRMS 8002.
- Exposição externa só pelo túnel do `tools/horilla/docker/online.ps1`, exceção aprovada pelo mantenedor. Nada de abrir porta, mudar o bind ou publicar de outro jeito sem perguntar.
- Não edite upstream/. Toda alteração vai em custom/, registrada com tipo e horas.
- Antes de apagar histórico, force-push ou mudar visibilidade do repo, pergunte.

## Como trabalhar

- Siga as fases da SPEC, uma branch e um PR por fase.
- Para cada cenário, preencha README.md, run.md e result.md na pasta dele.
- Prefira registrar uma lacuna a esconder com gambiarra. Lacuna honesta vale mais.
- Fixe versões e anote o SHA de cada upstream em docs/versions.md.
- Ao terminar uma fase, resuma o que foi feito e o que ficou pendente no PR.
