from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from origen.models import Avaluador, Avaluo, Cliente, Relacion


def validar_tamano_foto(archivo):
    if archivo.size > 5 * 1024 * 1024:
        raise ValidationError("La imagen no puede superar los 5 MB.")


class Radicacion(forms.ModelForm):
    cliente_nuevo = forms.BooleanField(required=False, label="Registrar un cliente nuevo")

    class Meta:
        model = Avaluo
        fields = ["id", "cliente", "entidad", "producto", "observacion", "fecha_entrega_doc"]
        labels = {
            "id": "ID-Avalúos",
            "cliente": "Cliente",
            "entidad": "Entidad",
            "producto": "Producto",
            "observacion": "Observación",
            "fecha_entrega_doc": "Fecha de entrega de documentos",
        }
        widgets = {
            "fecha_entrega_doc": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):    
        super().__init__(*args, **kwargs)
        self.fields["cliente"].required = False
        for campo in ("entidad", "producto"):
            self.fields[campo].required = True

    def clean(self):
        datos = super().clean()
        if not datos.get("cliente_nuevo") and not datos.get("cliente"):
            self.add_error("cliente", "Selecciona un cliente existente o registra uno nuevo.")
        if datos.get("producto") and datos.get("entidad") and not Relacion.objects.filter(
                entidad=datos["entidad"], producto=datos["producto"]).exists():
            self.add_error("producto", "El producto no está habilitado para esta entidad.")
        return datos


class Valoracion(forms.Form):
    fecha_visita = forms.DateField(label="Fecha de visita", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    nota = forms.CharField(label="Concepto del avaluador", widget=forms.Textarea)


class Dictamen(forms.Form):
    decision = forms.ChoiceField(
        label="Decisión",
        choices=[
            ("TERMINADO PENDIENTE DE ENVIAR AL CLIENTE", "Aprobar y enviar a Recepción"),
            ("CORRECCION", "Devolver al avaluador para corrección"),
        ],
    )
    nota = forms.CharField(label="Observación de revisión", widget=forms.Textarea)


class AsignacionAvaluadorForm(forms.Form):
    avaluador = forms.ModelChoiceField(
        queryset=Avaluador.objects.none(),
        label="Avaluador asignado",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["avaluador"].queryset = Avaluador.objects.order_by("nombre", "pk")


class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["nombre", "tipo_documento", "documento"]
        labels = {
            "nombre": "Nombre del cliente",
            "tipo_documento": "Tipo de documento",
            "documento": "Documento",
        }
        widgets = {
            "tipo_documento": forms.Select(),
            "documento": forms.NumberInput(),
        }
        
class OfertaForm(forms.Form):
    avaluo = forms.ModelChoiceField(
        queryset=Avaluo.objects.none(),
        label="Avalúo",
    )
    link_oferta = forms.URLField(label="Link de la oferta", widget=forms.URLInput())
    precio_venta = forms.DecimalField(
        label="Precio de venta",
        min_value=Decimal("0.01"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={"min": "0.01", "step": "0.01"}),
    )
    precio_negociado = forms.DecimalField(
        label="Precio negociado",
        min_value=Decimal("0"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
    )
    foto = forms.ImageField(
        label="Imagen de la oferta",
        required=False,
        validators=[validar_tamano_foto],
        widget=forms.ClearableFileInput(attrs={"accept": "image/*"}),
    )
    porcentaje_negociado = forms.FloatField(
        label="Porcentaje negociado",
        required=False,
        disabled=True,
        widget=forms.NumberInput(attrs={"step": "0.01"}),
    )

    def __init__(self, *args, avaluos=None, **kwargs):
        super().__init__(*args, **kwargs)
        if avaluos is not None:
            self.fields["avaluo"].queryset = avaluos

    def clean(self):
        datos = super().clean()
        precio_venta = datos.get("precio_venta")
        precio_negociado = datos.get("precio_negociado")
        if precio_venta is not None and precio_venta > 0 and precio_negociado is not None:
            datos["porcentaje_negociado"] = float(
                (precio_venta - precio_negociado) / precio_venta * Decimal("100")
            )
        return datos