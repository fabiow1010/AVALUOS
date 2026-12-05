from django.db.models import Q
from origen.models import Avaluo
from .models import VinculoAvaluador

RECEPCION = "Recepción"
AVALUADOR = "Avaluador"
REVISOR = "Revisor"
ADMIN = "Administrador"

RADICADO = "RADICADO"
PENDIENTE_ASIGNACION = "PENDIENTE ASIGNACION"
MONTAJE = "MONTAJE"
CORRECCION = "CORRECCION"
EN_REVISION = "EN REVISION"
PENDIENTE_ENVIO_CLIENTE = "TERMINADO PENDIENTE DE ENVIAR AL CLIENTE"
ENTREGADO = "ENTREGADO"


def roles(user):
    grupos = set(user.groups.values_list("name", flat=True))
    if user.is_superuser:
        grupos.add(ADMIN)
    return grupos


def asignado(user):
    return VinculoAvaluador.objects.filter(usuario=user).values_list("t_id", flat=True).first()


def visibles(user, grupos):
    registros = Avaluo.objects.select_related("cliente", "entidad", "producto", "avaluador_asig").order_by("-pk")
    if grupos & {ADMIN, RECEPCION}:
        return registros
    filtro = Q(pk__in=[])
    if REVISOR in grupos:
        filtro |= Q(estado__in=[PENDIENTE_ASIGNACION, EN_REVISION, "REVISADO"])
    if AVALUADOR in grupos:
        identificador = asignado(user)
        if identificador is not None:
            filtro |= Q(avaluador_asig_id=identificador)
    return registros.filter(filtro)
