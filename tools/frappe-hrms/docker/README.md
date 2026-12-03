# Frappe HRMS: docker

Pendente (F2b, adiada; o ambiente, Docker com WSL2 ou Codespaces, ainda será decidido). Aqui entram o `compose.yml` próprio, o `.env.example`, o `apps.json` e os scripts de subida do Frappe HRMS.

Regras para a Fase 2:

- Porta publicada só em `127.0.0.1:8002`.
- Imagem própria construída pelo `frappe_docker` com frappe, erpnext e hrms nas tags de [docs/versions.md](../../../docs/versions.md). O `hrms/docker` do upstream não serve para isso: ele roda `bench get-app` sem versão e usa `frappe/bench:latest`, então ignora a fixação (ver [docs/upstream-facts.md](../../../docs/upstream-facts.md)).
- Rede, volumes e nome de projeto próprios, sem nada compartilhado com o Horilla.
- Mailpit local para os e-mails de teste.
- Só `.env.example` no git; o `.env` fica fora.
