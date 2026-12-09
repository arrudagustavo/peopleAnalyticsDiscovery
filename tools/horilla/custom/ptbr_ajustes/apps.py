"""Aplica os ajustes de pt-BR quando o Django sobe.

Histórico de atividades (horilla_audit/activity_feed.py), o painel "Atividade" das fichas:

1. O upstream monta o evento de criação como f"{verbose_name} created" (e "deleted",
   "updated") em horilla_views/history_methods.py, sem gettext. Em pt-BR aparecia
   "candidato created". O texto vira a frase do evento em history_action_phrase(); aqui ela
   passa a "registro de candidato criado", no mesmo padrão das frases que o catálogo já
   traduz ("registro criado", "%(field)s atualizado"). "registro de" evita errar o gênero.
2. Valores booleanos das alterações saíam como "True" e "False" (str(valor) em
   _normalize_tracking_change e o texto do django-auditlog). _plain_text(), por onde todos
   os valores passam, passa a mostrar "Sim" e "Não".

As duas funções são chamadas pelo nome global dentro de activity_feed.py, então trocar o
atributo do módulo vale para todos os chamadores.

Rótulos fixos em inglês nas telas genéricas (horilla_views):

3. Várias views definem o menu de ações como texto puro, sem gettext (ex.: o card do
   candidato no pipeline, recruitment/cbv/pipeline.py: "Add to Talent Pool", "Request
   Document", "Add to Rejected"). O catálogo já tem a tradução desses textos. Em
   TemplateResponseMixin.render_to_response(), as listas *actions do contexto passam a ter
   os rótulos ("action" e "title") traduzidos. Copia as listas: não altera a classe.
   Não dá para usar setup() nem dispatch(): as views genéricas do Horilla têm as_view()
   próprio, que não chama setup(), e @method_decorator(name="dispatch") guarda o
   dispatch() original antes deste app subir.
4. O primeiro item dos selects vem fixo como "Select option" (horilla_views/views.py e
   generic/cbv/views.py). ChoiceWidget.create_option traduz só esse texto.
"""

import re

from django.apps import AppConfig
from django.utils.translation import gettext as _

_EVENTO = re.compile(r"^(?P<modelo>.+) (?P<acao>created|deleted|updated)$")


class PtbrAjustesConfig(AppConfig):
    name = "ptbr_ajustes"
    verbose_name = "Ajustes de pt-BR"

    def ready(self):
        from horilla_audit import activity_feed as af

        if getattr(af, "_ptbr_ajustado", False):
            return
        frase_original = af.history_action_phrase
        texto_original = af._plain_text

        def history_action_phrase(changes, fallback=None):
            frase = frase_original(changes, fallback=fallback)
            m = _EVENTO.match(frase or "") if fallback and frase == fallback else None
            if not m:
                return frase
            modelo = m["modelo"]
            if m["acao"] == "created":
                return _("record of %(model)s created") % {"model": modelo}
            if m["acao"] == "deleted":
                return _("record of %(model)s deleted") % {"model": modelo}
            return _("record of %(model)s updated") % {"model": modelo}

        def _plain_text(value):
            if value is True or value == "True":
                return _("Yes")
            if value is False or value == "False":
                return _("No")
            return texto_original(value)

        af.history_action_phrase = history_action_phrase
        af._plain_text = _plain_text
        af._ptbr_ajustado = True
        _ajustar_acoes_das_views()
        _ajustar_select_option()


_CHAVES_ROTULO = ("action", "title")


def _traduz_acoes(lista):
    novas = []
    for item in lista:
        if isinstance(item, dict) and any(isinstance(item.get(k), str) for k in _CHAVES_ROTULO):
            item = dict(item)
            for k in _CHAVES_ROTULO:
                if isinstance(item.get(k), str) and item[k].strip():
                    item[k] = _(item[k])
        novas.append(item)
    return novas


def _ajustar_acoes_das_views():
    from django.views.generic.base import TemplateResponseMixin

    render_original = TemplateResponseMixin.render_to_response

    def render_to_response(self, context, **response_kwargs):
        if isinstance(context, dict):
            for nome, valor in list(context.items()):
                if nome.endswith("actions") and isinstance(valor, list) and valor:
                    context[nome] = _traduz_acoes(valor)
        return render_original(self, context, **response_kwargs)

    TemplateResponseMixin.render_to_response = render_to_response


def _ajustar_select_option():
    from django.forms.widgets import ChoiceWidget

    criar_original = ChoiceWidget.create_option

    def create_option(self, name, value, label, *args, **kwargs):
        if label == "Select option":
            label = _("Select option")
        return criar_original(self, name, value, label, *args, **kwargs)

    ChoiceWidget.create_option = create_option
