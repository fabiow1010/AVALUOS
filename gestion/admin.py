from django.contrib import admin
from django import forms
from origen.models import Avaluador
from .models import VinculoAvaluador


class VinculoForm(forms.ModelForm):
    t_id = forms.TypedChoiceField(label="Avaluador del catálogo", coerce=int)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["t_id"].choices = [(a.pk, str(a)) for a in Avaluador.objects.order_by("nombre")]


@admin.register(VinculoAvaluador)
class VinculoAdmin(admin.ModelAdmin):
    form = VinculoForm
    list_display = ("usuario", "t_id")


admin.site.site_header = "Administración de avalúos"
