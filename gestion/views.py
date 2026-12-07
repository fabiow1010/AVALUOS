import json
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction, IntegrityError
from django.db.models import BooleanField, Case, Q, Value, When
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac, constant_time_compare
from django.views.decorators.http import require_GET, require_http_methods
from PIL import Image, UnidentifiedImageError

from .forms import AsignacionAvaluadorForm, ClienteForm, Dictamen, OfertaForm, Radicacion, Valoracion
from origen.models import Avaluo, Entidad, Oferta, Producto, Relacion, rel_avaluo_oferta
from .perfiles import (
    ADMIN,
    AVALUADOR,
    CORRECCION,
    EN_REVISION,
    ENTREGADO,
    MONTAJE,
    PENDIENTE_ASIGNACION,
    PENDIENTE_ENVIO_CLIENTE,
    RADICADO,
    RECEPCION,
    REVISOR,
    asignado,
    roles,
    visibles,
)


class _EdicionConcurrente(Exception):
    pass


def _snapshot_expediente(expediente):
    return {
        "pk": expediente.pk,
        "estado": expediente.estado,
        "cliente_id": expediente.cliente_id,
        "entidad_id": expediente.entidad_id,
        "producto_id": expediente.producto_id,
        "observacion": expediente.observacion,
        "fecha_entrega_doc": expediente.fecha_entrega_doc,
        "avaluador_asig_id": expediente.avaluador_asig_id,
        "causal_aplazamiento": expediente.causal_aplazamiento,
        "created_at": expediente.created_at,
        "fecha_asig_ava": expediente.fecha_asig_ava,
        "fecha_visita": expediente.fecha_visita,
        "fecha_entrega_ava": expediente.fecha_entrega_ava,
        "fecha_revision": expediente.fecha_revision,
    }


def _version_expediente(snapshot):
    return salted_hmac(
        "gestion.radicado.version",
        json.dumps(snapshot, sort_keys=True, default=str),
    ).hexdigest()


@login_required
def inicio(request):
    grupos = roles(request.user)
    registros = visibles(request.user, grupos)
    q = request.GET.get("q", "").strip()
    if q:
        registros = registros.filter(Q(cliente__nombre__icontains=q) | Q(pk=int(q) if q.isascii() and q.isdigit() and len(q)<=19 and int(q) <= 9223372036854775807 else -1))
    return render(request, "inicio.html", {
        "pagina": Paginator(registros, 25).get_page(request.GET.get("page")),
        "q": q, "radicar": bool(grupos & {ADMIN, RECEPCION}),
        "mercado": AVALUADOR in grupos, "grupos": sorted(grupos),
    })


@login_required
@require_GET
def productos_por_entidad(request):
    if not roles(request.user) & {ADMIN, RECEPCION}:
        raise PermissionDenied
    try:
        entidad_id = int(request.GET.get("entidad", ""))
    except ValueError:
        return HttpResponseBadRequest("Selecciona una entidad válida.")
    if entidad_id < 1:
        return HttpResponseBadRequest("Selecciona una entidad válida.")

    get_object_or_404(Entidad, pk=entidad_id)
    productos = Producto.objects.filter(
        pk__in=Relacion.objects.filter(entidad_id=entidad_id).values("producto_id")
    ).order_by("producto", "pk").values("id", "producto")
    return JsonResponse({"productos": list(productos)})


def _guardar_radicacion(form, cliente_form, crear_cliente):
    form_valido = form.is_valid()
    cliente_valido = not crear_cliente or cliente_form.is_valid()
    if not form_valido or not cliente_valido:
        return None

    try:
        with transaction.atomic(using="origen"):
            expediente = form.save(commit=False)
            if crear_cliente:
                cliente = cliente_form.save(commit=False)
                cliente.save(using="origen")
                expediente.cliente = cliente
            expediente.estado = RADICADO
            expediente.save(using="origen")
    except IntegrityError:
        form.add_error(None, "No se pudo radicar. Verifica el cliente, la entidad y el producto.")
        return None
    return expediente


def _actualizar_radicado(form, cliente_form, crear_cliente, snapshot, revision):
    form_valido = form.is_valid()
    cliente_valido = not crear_cliente or cliente_form.is_valid()
    if not form_valido or not cliente_valido:
        return False

    if not constant_time_compare(revision or "", _version_expediente(snapshot)):
        form.add_error(None, "El avalúo cambió. Recarga la ficha antes de guardar.")
        return False

    try:
        with transaction.atomic(using="origen"):
            cliente = form.cleaned_data["cliente"]
            if crear_cliente:
                cliente = cliente_form.save(commit=False)
                cliente.save(using="origen")

            cambios = {
                "cliente_id": cliente.pk,
                "entidad_id": form.cleaned_data["entidad"].pk,
                "producto_id": form.cleaned_data["producto"].pk,
                "observacion": form.cleaned_data["observacion"],
                "fecha_entrega_doc": form.cleaned_data["fecha_entrega_doc"],
            }
            actualizado = Avaluo.objects.filter(**snapshot).update(**cambios)
            if not actualizado:
                raise _EdicionConcurrente
    except _EdicionConcurrente:
        form.add_error(None, "El avalúo cambió. Recarga la ficha antes de guardar.")
        return False
    except IntegrityError:
        form.add_error(None, "No se pudo actualizar. Verifica el cliente, la entidad y el producto.")
        return False
    return True


@login_required
@require_http_methods(["GET", "POST"])
def nuevo(request):
    if not roles(request.user) & {ADMIN, RECEPCION}:
        raise PermissionDenied
    form = Radicacion(request.POST if request.method == "POST" else None)
    crear_cliente = request.method == "POST" and request.POST.get("cliente_nuevo") == "on"
    cliente_form = ClienteForm(request.POST if crear_cliente else None)
    expediente = (
        _guardar_radicacion(form, cliente_form, crear_cliente)
        if request.method == "POST"
        else None
    )
    if expediente is not None:
        return redirect("detalle", pk=expediente.pk)
    return render(request, "nuevo.html", {"form": form, "cliente_form": cliente_form})


@login_required
@require_http_methods(["GET", "POST"])
def editar(request, pk):
    grupos = roles(request.user)
    if not grupos & {ADMIN, RECEPCION}:
        raise PermissionDenied
    expediente = get_object_or_404(Avaluo, pk=pk)
    if ADMIN not in grupos and expediente.estado != RADICADO:
        raise PermissionDenied
    snapshot = _snapshot_expediente(expediente)
    form = Radicacion(
        request.POST if request.method == "POST" else None,
        instance=expediente,
    )
    crear_cliente = request.method == "POST" and request.POST.get("cliente_nuevo") == "on"
    cliente_form = ClienteForm(request.POST if crear_cliente else None)
    actualizado = (
        request.method == "POST"
        and _actualizar_radicado(
            form,
            cliente_form,
            crear_cliente,
            snapshot,
            request.POST.get("revision", ""),
        )
    )
    if actualizado:
        return redirect("detalle", pk=pk)
    return render(request, "editar.html", {
        "e": expediente,
        "form": form,
        "cliente_form": cliente_form,
        "revision": (
            request.POST.get("revision", "")
            if request.method == "POST"
            else _version_expediente(snapshot)
        ),
    })


def _ofertas_por_avaluo(avaluos):
    relaciones = rel_avaluo_oferta.objects.filter(
        avaluo_id__in=avaluos
    ).select_related("oferta_id").defer(
        "oferta_id__foto"
    ).annotate(
        tiene_foto=Case(
            When(oferta_id__foto__isnull=False, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        )
    ).order_by("-oferta_id__fecha_consulta")
    ofertas_por_avaluo = {}
    for relacion in relaciones:
        ofertas_por_avaluo.setdefault(relacion.avaluo_id.pk, []).append({
            "oferta": relacion.oferta_id,
            "tiene_foto": relacion.tiene_foto,
        })
    return ofertas_por_avaluo


@login_required
@require_GET
def foto_oferta(request, pk, oferta_pk):
    grupos = roles(request.user)
    expediente = get_object_or_404(visibles(request.user, grupos), pk=pk)
    relacion = get_object_or_404(
        rel_avaluo_oferta.objects.select_related("oferta_id"),
        avaluo_id=expediente.pk,
        oferta_id=oferta_pk,
    )
    imagen = bytes(relacion.oferta_id.foto or b"")
    if not imagen:
        raise Http404("La oferta no tiene una imagen.")

    try:
        with Image.open(BytesIO(imagen)) as archivo:
            tipo_contenido = Image.MIME.get(archivo.format)
    except (UnidentifiedImageError, OSError) as error:
        raise Http404("La imagen de la oferta no es válida.") from error
    if tipo_contenido is None:
        raise Http404("No se pudo identificar el formato de la imagen.")

    return HttpResponse(imagen, content_type=tipo_contenido)


@login_required
@require_http_methods(["GET", "POST"])
def mercado(request):
    grupos = roles(request.user)
    if AVALUADOR not in grupos:
        raise PermissionDenied

    avaluador_id = asignado(request.user)
    avaluos = Avaluo.objects.none()
    if avaluador_id is not None:
        avaluos = Avaluo.objects.filter(
            avaluador_asig_id=avaluador_id,
            estado__in=[MONTAJE, CORRECCION],
        ).select_related("cliente", "entidad", "producto").order_by("-pk")

    form = OfertaForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        avaluos=avaluos,
    )
    if request.method == "POST" and form.is_valid():
        archivo_foto = form.cleaned_data["foto"]
        foto_binaria = None
        if archivo_foto is not None:
            archivo_foto.seek(0)
            foto_binaria = archivo_foto.read()
        try:
            with transaction.atomic(using="origen"):
                expediente = Avaluo.objects.select_for_update().filter(
                    pk=form.cleaned_data["avaluo"].pk,
                    avaluador_asig_id=avaluador_id,
                    estado__in=[MONTAJE, CORRECCION],
                ).first()
                if expediente is None:
                    form.add_error("avaluo", "El avalúo ya no está disponible para crear ofertas.")
                else:
                    oferta = Oferta(
                        link_oferta=form.cleaned_data["link_oferta"],
                        precio_venta=form.cleaned_data["precio_venta"],
                        precio_negociado=form.cleaned_data["precio_negociado"],
                        foto=foto_binaria,
                    )
                    oferta.definir_porcentaje_negociado()
                    oferta.save(using="origen")
                    rel_avaluo_oferta.objects.create(
                        avaluo_id=expediente,
                        oferta_id=oferta,
                    )
        except IntegrityError:
            form.add_error(None, "No se pudo guardar la oferta. Intenta de nuevo.")
        else:
            if expediente is not None:
                return redirect("mercado")

    avaluos_lista = list(avaluos)
    ofertas_por_avaluo = _ofertas_por_avaluo(avaluos_lista)
    items = [
        {"avaluo": expediente, "ofertas": ofertas_por_avaluo.get(expediente.pk, [])}
        for expediente in avaluos_lista
    ]
    return render(request, "mercado.html", {
        "form": form,
        "items": items,
        "tiene_avaluador": avaluador_id is not None,
    })


@login_required
@require_http_methods(["GET", "POST"])
def detalle(request, pk):
    grupos = roles(request.user)
    expediente = get_object_or_404(visibles(request.user, grupos), pk=pk)
    form = None
    datos = request.POST if request.method == "POST" else None
    version = salted_hmac("gestion.avaluo.version", json.dumps([
        pk, expediente.estado, expediente.observacion, expediente.avaluador_asig_id,
        str(expediente.fecha_asig_ava), str(expediente.fecha_visita)])).hexdigest()
    if expediente.estado == PENDIENTE_ASIGNACION and grupos & {REVISOR, ADMIN}:
        form = AsignacionAvaluadorForm(datos)
    elif expediente.estado in (MONTAJE, CORRECCION, "PENDIENTE MONTAJE", "PENDIENTE VISITA") and (
            ADMIN in grupos or (AVALUADOR in grupos and expediente.avaluador_asig_id is not None
                                and expediente.avaluador_asig_id == asignado(request.user))):
        form = Valoracion(datos, initial={"fecha_visita": expediente.fecha_visita})
    elif expediente.estado == EN_REVISION and grupos & {REVISOR, ADMIN}:
        form = Dictamen(datos)
    accion = request.POST.get("accion") if request.method == "POST" else None
    error_accion = None
    if request.method == "POST":
        if accion:
            if accion == "enviar_asignacion":
                if not grupos & {ADMIN, RECEPCION}:
                    raise PermissionDenied
                estado_origen = RADICADO
                estado_destino = PENDIENTE_ASIGNACION
                detalle_accion = "Enviado a asignación"
            elif accion == "marcar_entregado":
                if not grupos & {ADMIN, RECEPCION}:
                    raise PermissionDenied
                estado_origen = PENDIENTE_ENVIO_CLIENTE
                estado_destino = ENTREGADO
                detalle_accion = "Enviado al cliente"
            else:
                raise PermissionDenied

            if not constant_time_compare(request.POST.get("revision", ""), version):
                error_accion = "El avalúo cambió. Recarga la ficha antes de continuar."
            elif expediente.estado != estado_origen:
                error_accion = "El avalúo ya no está en el estado esperado para esta acción."
            else:
                nota = f"{timezone.localdate()} · {request.user} · {detalle_accion}"
                observacion = "\n".join(filter(None, [expediente.observacion, nota]))
                actualizado = Avaluo.objects.filter(
                    pk=pk,
                    estado=estado_origen,
                    observacion=expediente.observacion,
                    avaluador_asig_id=expediente.avaluador_asig_id,
                ).update(estado=estado_destino, observacion=observacion)
                if actualizado:
                    return redirect("detalle", pk=pk)
                error_accion = "Otro usuario modificó el registro. Recarga la ficha."
        elif form is None:
            raise PermissionDenied
        elif not constant_time_compare(request.POST.get("revision", ""), version):
            form.add_error(None, "El avalúo cambió. Recarga la ficha antes de continuar.")
        elif form.is_valid():
            valores = form.cleaned_data
            hoy = timezone.localdate()
            if isinstance(form, AsignacionAvaluadorForm):
                estado = MONTAJE
                nota = f"{hoy} · {request.user} · Avaluador asignado: {valores['avaluador']}"
                cambios = {
                    "estado": estado,
                    "avaluador_asig_id": valores["avaluador"].pk,
                    "fecha_asig_ava": hoy,
                }
            elif isinstance(form, Valoracion):
                estado = EN_REVISION
                nota = f"{hoy} · {request.user} · {estado}: {valores['nota']}"
                cambios = {"estado": estado}
                cambios.update(fecha_visita=valores["fecha_visita"], fecha_entrega_ava=hoy)
            else:
                estado = valores["decision"]
                nota = f"{hoy} · {request.user} · {estado}: {valores['nota']}"
                cambios = {"estado": estado, "fecha_revision": hoy}
            cambios["observacion"] = "\n".join(filter(None, [expediente.observacion, nota]))
            actualizado = Avaluo.objects.filter(pk=pk, estado=expediente.estado,
                avaluador_asig_id=expediente.avaluador_asig_id, fecha_visita=expediente.fecha_visita,
                observacion=expediente.observacion).update(**cambios)
            if actualizado:
                if isinstance(form, (AsignacionAvaluadorForm, Dictamen)):
                    return redirect("inicio")
                return redirect("detalle", pk=pk)
            form.add_error(None, "Otro usuario modificó el registro. Recarga la ficha.")
    mostrar_ofertas = bool(grupos & {REVISOR, ADMIN})
    ofertas = (
        _ofertas_por_avaluo([expediente.pk]).get(expediente.pk, [])
        if mostrar_ofertas
        else []
    )
    return render(request, "revision.html" if REVISOR in grupos else "detalle.html", {
        "e": expediente,
        "form": form,
        "version": version,
        "ofertas": ofertas,
        "mostrar_ofertas": mostrar_ofertas,
        "puede_editar": bool(
            ADMIN in grupos or (RECEPCION in grupos and expediente.estado == RADICADO)
        ),
        "puede_enviar_asignacion": bool(
            grupos & {ADMIN, RECEPCION} and expediente.estado == RADICADO
        ),
        "puede_marcar_entregado": bool(
            grupos & {ADMIN, RECEPCION}
            and expediente.estado == PENDIENTE_ENVIO_CLIENTE
        ),
        "error_accion": error_accion,
    })

