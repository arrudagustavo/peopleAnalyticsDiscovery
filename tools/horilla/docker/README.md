# Horilla: docker

Pendente (Fase 2). Aqui entram o `compose.yml` próprio, o `.env.example` e os scripts de subida do Horilla.

Regras para a Fase 2:

- Porta publicada só em `127.0.0.1:8001`. O `docker-compose.yml` do upstream publica `8000:8000` em todas as interfaces e o nginx em `80:80`, então não usamos o compose dele direto.
- Rede, volumes e nome de projeto próprios, sem nada compartilhado com o Frappe HRMS.
- Mailpit local para os e-mails de teste.
- Só `.env.example` no git; o `.env` fica fora.
