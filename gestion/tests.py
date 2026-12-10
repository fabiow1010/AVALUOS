from io import BytesIO

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from origen.models import (
    Avaluador,
    Avaluo,
    AvaluoHistorial,
    Cliente,
    Entidad,
    Oferta,
    Producto,
    Relacion,
    rel_avaluo_oferta,
)
from .forms import Radicacion
from .models import VinculoAvaluador


class FlujoTest(TestCase):
    databases = {"default", "origen"}

    @classmethod
    def setUpClass(cls):
        call_command("preparar_demo", verbosity=0)
        super().setUpClass()

    def cuenta(self, nombre, grupo, staff=False):
        user = User.objects.create_user(nombre, is_staff=staff)
        user.groups.add(Group.objects.get(name=grupo))
        return user

    def setUp(self):
        self.recepcion = self.cuenta("recepcion", "Recepción")
        self.tecnico = self.cuenta("tecnico", "Avaluador")
        self.revisor = self.cuenta("revision", "Revisor")
        self.otro = self.cuenta("otro", "Avaluador")
        self.admin = self.cuenta("admin", "Administrador", True)
        self.ava = Avaluador.objects.get(raa="DEMO-01")
        VinculoAvaluador.objects.create(usuario=self.tecnico, t_id=self.ava.pk)
        self.datos = dict(cliente=Cliente.objects.first().pk, entidad=Entidad.objects.first().pk,
                          producto=Producto.objects.first().pk, avaluador_asig=self.ava.pk)

    def test_flujo(self):
        self.client.force_login(self.recepcion)
        self.assertEqual(self.client.post(reverse("nuevo"), self.datos).status_code, 302)
        objeto = Avaluo.objects.get()
        self.assertEqual(objeto.estado, "RADICADO")
        self.assertIsNone(objeto.avaluador_asig_id)
        url = reverse("detalle", args=[objeto.pk])
        self.client.force_login(self.otro)
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(self.recepcion)
        version = self.client.get(url).context["version"]
        response = self.client.post(url, {
            "revision": version,
            "accion": "enviar_asignacion",
        })
        self.assertRedirects(response, url)
        objeto.refresh_from_db()
        self.assertEqual(objeto.estado, "PENDIENTE ASIGNACION")

        self.client.force_login(self.revisor)
        version = self.client.get(url).context["version"]
        response = self.client.post(url, {
            "revision": version,
            "avaluador": self.ava.pk,
        })
        self.assertRedirects(response, reverse("inicio"))
        objeto.refresh_from_db()
        self.assertEqual(objeto.estado, "MONTAJE")
        self.assertEqual(objeto.avaluador_asig_id, self.ava.pk)

        self.client.force_login(self.tecnico)
        version = self.client.get(url).context["version"]
        response = self.client.post(url, {
            "revision": version,
            "nota": "Informe inicial",
            "fecha_visita": "2026-06-01",
        })
        self.assertRedirects(response, url)
        objeto.refresh_from_db()
        self.assertEqual(objeto.estado, "EN REVISION")

        self.client.force_login(self.revisor)
        version = self.client.get(url).context["version"]
        response = self.client.post(url, {
            "revision": version,
            "nota": "Corregir informe",
            "decision": "CORRECCION",
        })
        self.assertRedirects(response, reverse("inicio"))
        objeto.refresh_from_db()
        self.assertEqual(objeto.estado, "CORRECCION")

        self.client.force_login(self.tecnico)
        version = self.client.get(url).context["version"]
        response = self.client.post(url, {
            "revision": version,
            "nota": "Informe corregido",
            "fecha_visita": "2026-06-02",
        })
        self.assertRedirects(response, url)
        objeto.refresh_from_db()
        self.assertEqual(objeto.estado, "EN REVISION")

        self.client.force_login(self.revisor)
        version = self.client.get(url).context["version"]
        response = self.client.post(url, {
            "revision": version,
            "nota": "Aprobado",
            "decision": "TERMINADO PENDIENTE DE ENVIAR AL CLIENTE",
        })
        self.assertRedirects(response, reverse("inicio"))
        objeto.refresh_from_db()
        self.assertEqual(objeto.estado, "TERMINADO PENDIENTE DE ENVIAR AL CLIENTE")

        self.client.force_login(self.recepcion)
        self.assertContains(self.client.get("/"), "TERMINADO PENDIENTE DE ENVIAR AL CLIENTE")
        version = self.client.get(url).context["version"]
        response = self.client.post(url, {
            "revision": version,
            "accion": "marcar_entregado",
        })
        self.assertRedirects(response, url)
        objeto.refresh_from_db()
        self.assertEqual(objeto.estado, "ENTREGADO")
        self.assertIn("Aprobado", objeto.observacion)
        historial = list(
            AvaluoHistorial.objects.filter(avaluo_id=objeto.pk).order_by("pk")
        )
        self.assertEqual(
            [evento.accion for evento in historial],
            [
                "RADICACION",
                "ENVIO_ASIGNACION",
                "ASIGNACION_AVALUADOR",
                "ENVIO_REVISION",
                "DICTAMEN_REVISOR",
                "ENVIO_REVISION",
                "DICTAMEN_REVISOR",
                "ENTREGA_CLIENTE",
            ],
        )
        self.assertEqual(historial[0].usuario_id, self.recepcion.pk)
        self.assertEqual(historial[-1].usuario_id, self.recepcion.pk)

    def test_revisor_ve_ofertas_asociadas_en_la_ficha(self):
        expediente = Avaluo.objects.create(
            avaluador_asig=self.ava,
            estado="EN REVISION",
        )
        archivo_foto = BytesIO()
        Image.new("RGB", (1, 1), color="blue").save(archivo_foto, format="PNG")
        foto = archivo_foto.getvalue()
        oferta = Oferta.objects.create(
            link_oferta="https://example.com/oferta-revision",
            precio_venta="150000.00",
            precio_negociado="130000.00",
            porcentaje_negociado=13.33,
            foto=foto,
        )
        rel_avaluo_oferta.objects.create(
            avaluo_id=expediente,
            oferta_id=oferta,
        )
        self.client.force_login(self.revisor)

        response = self.client.get(reverse("detalle", args=[expediente.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "revision.html")
        oferta_lista = response.context["ofertas"][0]
        self.assertTrue(oferta_lista["tiene_foto"])
        self.assertIn("foto", oferta_lista["oferta"].get_deferred_fields())
        self.assertContains(response, "Ofertas asociadas")
        self.assertContains(response, "https://example.com/oferta-revision")
        self.assertContains(response, "Precio de venta")
        self.assertContains(response, "Precio negociado")
        self.assertContains(response, "Ver foto")

        foto_url = reverse(
            "foto_oferta",
            args=[expediente.pk, oferta.pk],
        )
        respuesta_foto = self.client.get(foto_url)
        self.assertEqual(respuesta_foto.status_code, 200)
        self.assertEqual(respuesta_foto["Content-Type"], "image/png")
        self.assertEqual(respuesta_foto.content, foto)

        self.client.force_login(self.otro)
        self.assertEqual(self.client.get(foto_url).status_code, 404)

    def test_acceso_admin(self):
        self.client.force_login(self.recepcion)
        self.assertNotContains(self.client.get("/"), "Administración")
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/"), "Administración")
        self.assertContains(self.client.get("/admin/"), "Usuarios")
        self.assertEqual(self.client.get("/admin/origen/avaluo/").status_code, 200)

    def test_radicacion_renderiza_campos_de_fecha(self):
        self.client.force_login(self.recepcion)
        response = self.client.get(reverse("nuevo"))
        self.assertContains(response, 'id="cliente-existente"')
        self.assertContains(response, 'id="cliente-nuevo"')
        self.assertContains(response, "actualizarCliente")
        self.assertContains(response, reverse("productos_por_entidad"))
        self.assertContains(response, "cargarProductos")
        for campo in Radicacion.Meta.fields:
            if campo.startswith("fecha_"):
                self.assertContains(response, f'<input type="date" name="{campo}"', html=False)

    def test_radicacion_crea_y_asigna_cliente_nuevo(self):
        self.client.force_login(self.recepcion)
        datos = self.datos.copy()
        datos.pop("cliente")
        datos.update({
            "cliente_nuevo": "on",
            "nombre": "Cliente recién registrado",
            "tipo_documento": "NIT",
            "documento": "900123456",
        })

        response = self.client.post(reverse("nuevo"), datos)

        self.assertEqual(response.status_code, 302)
        cliente = Cliente.objects.get(nombre="Cliente recién registrado")
        self.assertEqual(Avaluo.objects.get().cliente, cliente)

    def test_productos_se_filtran_por_entidad(self):
        self.client.force_login(self.recepcion)

        response = self.client.get(
            reverse("productos_por_entidad"),
            {"entidad": self.datos["entidad"]},
        )

        self.assertEqual(response.status_code, 200)
        productos = response.json()["productos"]
        self.assertEqual(len(productos), 1)
        self.assertEqual(productos[0]["id"], self.datos["producto"])

    def test_editar_avaluo_actualiza_datos_y_preserva_estado(self):
        expediente = Avaluo.objects.create(
            cliente_id=self.datos["cliente"],
            entidad_id=self.datos["entidad"],
            producto_id=self.datos["producto"],
            avaluador_asig_id=self.datos["avaluador_asig"],
            estado="RADICADO",
            observacion="Observación anterior",
        )
        self.client.force_login(self.recepcion)
        url = reverse("editar", args=[expediente.pk])
        pagina = self.client.get(url)
        self.assertContains(pagina, f"Editar avalúo #{expediente.pk}")

        datos = self.datos.copy()
        datos.update({
            "observacion": "Observación corregida",
            "fecha_entrega_doc": "2026-01-02",
            "revision": pagina.context["revision"],
        })
        response = self.client.post(url, datos)

        self.assertRedirects(response, reverse("detalle", args=[expediente.pk]))
        expediente.refresh_from_db()
        self.assertEqual(expediente.observacion, "Observación corregida")
        self.assertEqual(str(expediente.fecha_entrega_doc), "2026-01-02")
        self.assertEqual(expediente.estado, "RADICADO")

    def test_historial_registra_usuario_y_admin_puede_restaurar_sin_borrar_eventos(self):
        self.client.force_login(self.recepcion)
        self.client.post(reverse("nuevo"), self.datos)
        expediente = Avaluo.objects.get()
        evento_creacion = AvaluoHistorial.objects.get(
            avaluo_id=expediente.pk,
            accion="RADICACION",
        )
        self.assertEqual(evento_creacion.usuario_id, self.recepcion.pk)

        url_edicion = reverse("editar", args=[expediente.pk])
        pagina_edicion = self.client.get(url_edicion)
        self.client.post(url_edicion, {
            **self.datos,
            "observacion": "Cambio que se restaurará",
            "fecha_entrega_doc": "2026-03-04",
            "revision": pagina_edicion.context["revision"],
        })
        evento_edicion = AvaluoHistorial.objects.get(
            avaluo_id=expediente.pk,
            accion="EDICION_RADICACION",
        )
        self.assertEqual(
            evento_edicion.datos_antes["observacion"],
            evento_creacion.datos_despues["observacion"],
        )
        self.assertEqual(evento_edicion.datos_despues["observacion"], "Cambio que se restaurará")
        self.assertEqual(evento_edicion.datos_despues["fecha_entrega_doc"], "2026-03-04")

        url_historial = reverse("historial_avaluo", args=[expediente.pk])
        self.assertContains(self.client.get(url_historial), "Cambio que se restaurará")
        respuesta_no_autorizada = self.client.post(
            url_historial,
            {"historial_id": evento_creacion.pk},
        )
        self.assertEqual(respuesta_no_autorizada.status_code, 403)
        self.assertEqual(AvaluoHistorial.objects.filter(avaluo_id=expediente.pk).count(), 2)

        self.client.force_login(self.admin)
        respuesta = self.client.post(
            url_historial,
            {"historial_id": evento_creacion.pk},
        )
        self.assertRedirects(respuesta, url_historial)
        expediente.refresh_from_db()
        self.assertEqual(expediente.estado, "RADICADO")
        self.assertEqual(
            expediente.observacion,
            evento_creacion.datos_despues["observacion"],
        )
        self.assertIsNone(expediente.fecha_entrega_doc)
        self.assertEqual(AvaluoHistorial.objects.filter(avaluo_id=expediente.pk).count(), 3)
        evento_restauracion = AvaluoHistorial.objects.filter(
            avaluo_id=expediente.pk,
            accion="RESTAURACION",
        ).get()
        self.assertEqual(evento_restauracion.usuario_id, self.admin.pk)
        self.assertEqual(evento_restauracion.restauracion_de, evento_creacion.pk)

    def test_editar_rechaza_version_obsoleta_y_preserva_cambios_concurrentes(self):
        expediente = Avaluo.objects.create(
            estado="RADICADO",
            cliente_id=self.datos["cliente"],
            entidad_id=self.datos["entidad"],
            producto_id=self.datos["producto"],
            observacion="Original",
        )
        self.client.force_login(self.recepcion)
        url = reverse("editar", args=[expediente.pk])
        pagina = self.client.get(url)
        revision = pagina.context["revision"]

        Avaluo.objects.filter(pk=expediente.pk).update(observacion="Cambio de otro usuario")
        response = self.client.post(url, {
            **self.datos,
            "observacion": "Edición obsoleta",
            "revision": revision,
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "El avalúo cambió")
        expediente.refresh_from_db()
        self.assertEqual(expediente.observacion, "Cambio de otro usuario")

    def test_edicion_abierta_no_revierte_envio_a_asignacion(self):
        expediente = Avaluo.objects.create(
            estado="RADICADO",
            cliente_id=self.datos["cliente"],
            entidad_id=self.datos["entidad"],
            producto_id=self.datos["producto"],
        )
        self.client.force_login(self.recepcion)
        url = reverse("editar", args=[expediente.pk])
        pagina = self.client.get(url)
        datos = {
            **self.datos,
            "observacion": "Formulario abierto antes del envío",
            "revision": pagina.context["revision"],
        }

        Avaluo.objects.filter(pk=expediente.pk).update(estado="PENDIENTE ASIGNACION")
        response = self.client.post(url, datos)

        self.assertEqual(response.status_code, 403)
        expediente.refresh_from_db()
        self.assertEqual(expediente.estado, "PENDIENTE ASIGNACION")
        self.assertNotEqual(expediente.observacion, "Formulario abierto antes del envío")

    def test_recepcion_solo_puede_editar_antes_de_enviar_a_revision(self):
        radicado = Avaluo.objects.create(estado="RADICADO")
        en_montaje = Avaluo.objects.create(estado="MONTAJE", avaluador_asig=self.ava)
        self.client.force_login(self.recepcion)

        self.assertEqual(
            self.client.get(reverse("editar", args=[radicado.pk])).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("editar", args=[en_montaje.pk])).status_code,
            403,
        )
        self.assertContains(self.client.get(reverse("detalle", args=[radicado.pk])), "Editar avalúo")
        self.assertNotContains(self.client.get(reverse("detalle", args=[en_montaje.pk])), "Editar avalúo")

    def test_editar_avaluo_restringido_a_recepcion_y_admin(self):
        expediente = Avaluo.objects.create(avaluador_asig=self.ava)
        self.client.force_login(self.tecnico)

        response = self.client.get(reverse("editar", args=[expediente.pk]))

        self.assertEqual(response.status_code, 403)

    def test_mercado_crea_oferta_y_la_asocia_a_avaluo_en_montaje(self):
        expediente = Avaluo.objects.create(
            avaluador_asig=self.ava,
            estado="MONTAJE",
        )
        self.client.force_login(self.tecnico)
        url = reverse("mercado")
        self.assertContains(self.client.get(url), f"Avalúo #{expediente.pk}")
        imagen = BytesIO()
        Image.new("RGB", (1, 1), color="white").save(imagen, format="PNG")
        imagen_bytes = imagen.getvalue()

        response = self.client.post(url, {
            "avaluo": expediente.pk,
            "link_oferta": "https://example.com/oferta",
            "precio_venta": "123456789012345.67",
            "precio_negociado": "90000000000000.00",
            "foto": SimpleUploadedFile("oferta.png", imagen_bytes, content_type="image/png"),
        })

        self.assertRedirects(response, url)
        oferta = Oferta.objects.get()
        porcentaje_esperado = float(
            (oferta.precio_venta - oferta.precio_negociado) / oferta.precio_venta * 100
        )
        self.assertAlmostEqual(oferta.porcentaje_negociado, porcentaje_esperado)
        self.assertEqual(oferta.foto, imagen_bytes)
        relacion = rel_avaluo_oferta.objects.get()
        self.assertEqual(relacion.avaluo_id, expediente)
        self.assertEqual(relacion.oferta_id, oferta)
        mercado = self.client.get(url)
        self.assertContains(mercado, "Ver foto")
        oferta_listada = mercado.context["items"][0]["ofertas"][0]
        self.assertTrue(oferta_listada["tiene_foto"])
        self.assertIn("foto", oferta_listada["oferta"].get_deferred_fields())

    def test_mercado_rechaza_archivo_que_no_es_imagen(self):
        expediente = Avaluo.objects.create(
            avaluador_asig=self.ava,
            estado="MONTAJE",
        )
        self.client.force_login(self.tecnico)

        response = self.client.post(reverse("mercado"), {
            "avaluo": expediente.pk,
            "link_oferta": "https://example.com/oferta",
            "precio_venta": "100000.00",
            "precio_negociado": "90000.00",
            "foto": SimpleUploadedFile(
                "oferta.png",
                b"esto no es una imagen",
                content_type="image/png",
            ),
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["form"].errors.as_data()["foto"][0].code,
            "invalid_image",
        )
        self.assertFalse(Oferta.objects.exists())

    def test_mercado_no_admite_avaluos_fuera_del_perfil_o_estado(self):
        otro_valuador = Avaluador.objects.create(
            nombre="Otro avaluador",
            raa="DEMO-02",
        )
        expedientes = [
            Avaluo.objects.create(avaluador_asig=self.ava, estado="REVISADO"),
            Avaluo.objects.create(avaluador_asig=otro_valuador, estado="MONTAJE"),
        ]
        self.client.force_login(self.tecnico)
        datos = {
            "link_oferta": "https://example.com/oferta",
            "precio_venta": "100000.00",
            "precio_negociado": "90000.00",
        }

        for expediente in expedientes:
            response = self.client.post(
                reverse("mercado"),
                {**datos, "avaluo": expediente.pk},
            )
            self.assertEqual(response.status_code, 200)
            self.assertFalse(Oferta.objects.exists())

    def test_mercado_restringido_al_perfil_avaluador(self):
        self.client.force_login(self.recepcion)

        response = self.client.get(reverse("mercado"))

        self.assertEqual(response.status_code, 403)

    def test_mercado_permite_ofertas_durante_correccion(self):
        expediente = Avaluo.objects.create(
            avaluador_asig=self.ava,
            estado="CORRECCION",
        )
        self.client.force_login(self.tecnico)

        response = self.client.get(reverse("mercado"))

        self.assertContains(response, f"Avalúo #{expediente.pk}")

    def test_relacion_y_version(self):
        self.client.force_login(self.recepcion)
        self.datos["producto"] = Producto.objects.create(producto="SAE").pk
        self.assertContains(self.client.post(reverse("nuevo"), self.datos), "no está habilitado")
        self.assertFalse(Avaluo.objects.exists())
        obj = Avaluo.objects.create(avaluador_asig=self.ava, estado="MONTAJE")
        self.client.force_login(self.tecnico)
        url = reverse("detalle", args=[obj.pk])
        version = self.client.get(url).context["version"]
        Avaluo.objects.filter(pk=obj.pk).update(observacion="Cambio simultáneo")
        response = self.client.post(url, {"revision": version, "nota": "Informe", "fecha_visita": "2026-06-01"})
        self.assertContains(response, "El avalúo cambió")
        obj.refresh_from_db()
        self.assertEqual(obj.observacion, "Cambio simultáneo")
