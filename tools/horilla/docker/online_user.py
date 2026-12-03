"""Login de avaliação para quem acessa o Horilla pelo túnel (online.ps1).

Usa a pessoa fictícia da diretoria de Pessoas (badge HORILLA_EVAL_BADGE, padrão C0004)
e troca o usuário dela para HORILLA_EVAL_USER, com a senha HORILLA_EVAL_PASSWORD do
docker/.env. Ela vira superusuária para o time poder abrir todas as telas. Assim o
admin local não é compartilhado, e quem entra vê o "Meu painel" de uma pessoa com dados.

Idempotente: rodar de novo só reaplica usuário, senha e permissões.
Uso (o online.ps1 já faz): python online_user.py <upstream>
"""

import os
import sys

sys.path.insert(0, os.path.abspath(sys.argv[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "native_settings")

import django  # noqa: E402

django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from employee.models import Employee  # noqa: E402

usuario = os.environ["HORILLA_EVAL_USER"]
senha = os.environ["HORILLA_EVAL_PASSWORD"]
badge = os.environ.get("HORILLA_EVAL_BADGE", "C0004")

emp = Employee._base_manager.filter(badge_id=badge).first()
if emp is None or emp.employee_user_id is None:
    sys.exit(f"Pessoa {badge} sem usuário. Rode o load-data.ps1 antes.")

User = get_user_model()
outro = User.objects.filter(username=usuario).exclude(pk=emp.employee_user_id_id).first()
if outro:
    sys.exit(f"O usuário {usuario} já existe e é de outra pessoa. Escolha outro HORILLA_EVAL_USER.")

u = emp.employee_user_id
u.username = usuario
u.set_password(senha)
u.is_active = u.is_staff = u.is_superuser = True
# Sem isso o Horilla obriga a trocar a senha no primeiro acesso (base/middleware.py),
# e o primeiro do time a entrar mudaria a senha de todos.
if hasattr(u, "is_new_employee"):
    u.is_new_employee = False
u.save()
print(f"Login de avaliação pronto: {usuario} ({emp.get_full_name()}, {badge}).")
