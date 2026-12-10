from uuid import uuid4

from django.db import models
from django.utils.timezone import now
from .fields import NumericField


class Avaluador(models.Model):
    t_id = models.AutoField(primary_key=True)
    ua_id = models.UUIDField(unique=True, default=uuid4)
    nombre = models.TextField()
    raa = models.TextField(unique=True)

    class Meta:
        managed = False
        db_table = "avaluador"
        verbose_name = "avaluador"
        verbose_name_plural = "avaluadores"

    def __str__(self):
        return f"{self.nombre} · {self.raa}"


class Entidad(models.Model):
    id = models.BigAutoField(primary_key=True)
    nombre = models.TextField(choices=[(v, v) for v in ["DAVIBANK","BANCOLOMBIA","BANCO CAJA SOCIAL","ACTIVOS COLOMBIA","FONDO NACIONAL DEL AHORRO","INMOBILIARIAS","BANCO DE OCCIDENTE","PARTICULAR","BANCO POPULAR","PROMEDICO","SEGUROS BOLIVAR","AV VILLAS","FUNDACION GRUPO SOCIAL"]])

    class Meta:
        managed = False
        db_table = "entidades"
        verbose_name = "entidad"
        verbose_name_plural = "entidades"

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    id = models.BigAutoField(primary_key=True)
    producto = models.TextField(choices=[(v, v) for v in ["SAE","FRV","CONSTITUCION DE GARANTIA","REMATE","RESTITUCION","ADJUDICACIONES","MANTENIMIENTO DE GARANTIAS","BANCA COMERCIAL","DACION EN PAGO","LEASING HABITACIONAL","GARANTIAS HIPOTECARIAS","PARTICULAR","AVALUO","AVANCE DE OBRA","BCS","COLMENA SEGUROS","EMPRENDER REGION","INVERSORA COLMENA","NEWMARK","AR INMOBILIARIA","MESA INMOBILIARIA","NIDIA PUERTO","ELON AYLA","VALOR TIERRA","CUSHMAN","ABG CONSORCIO","DALIA HERNANDEZ","INMUEBLES PROPIOS","LEASING COMERCIAL","EMPLEADO","CONSTRUCTOR","SERFINANZA"]])
    descripcion = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "producto"

    def __str__(self):
        return self.producto


class Relacion(models.Model):
    id = models.BigAutoField(primary_key=True)
    producto = models.ForeignKey(Producto, models.PROTECT, db_column="producto_id", null=True, blank=True)
    entidad = models.ForeignKey(Entidad, models.PROTECT, db_column="entidad_id", null=True, blank=True)

    class Meta:
        managed = False
        db_table = "rel_entidad_producto"
        verbose_name = "relación entidad–producto"
        verbose_name_plural = "relaciones entidad–producto"

    def __str__(self):
        return f"{self.entidad} · {self.producto}"


class Cliente(models.Model):
    id = models.BigAutoField(primary_key=True)
    nombre = models.TextField()
    documento = NumericField(null=True, blank=True)
    tipo_documento = models.TextField(choices=[(v, v) for v in ["CEDULA CIUDADANA","CEDULA EXTRANJERIA","NIT","TAREJETA DE IDENTIDAD","NA"]], null=True, blank=True, default="NA")

    class Meta:
        managed = False
        db_table = "cliente"

    def __str__(self):
        return self.nombre


class Avaluo(models.Model):
    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField(default=now)
    entidad = models.ForeignKey(Entidad, models.PROTECT, db_column="entidad_id", null=True, blank=True)
    cliente = models.ForeignKey(Cliente, models.PROTECT, db_column="cliente_id", null=True, blank=True)
    estado = models.TextField(
        choices=[(v, v) for v in [
            "CORRECCION",
            "DESISTIDO",
            "EN REVISION",
            "ENTREGADO",
            "ENVIADO DIGITAL",
            "MONTAJE",
            "PENDIENTE ASIGNACION",
            "TERMINADO PENDIENTE DE ENVIAR AL CLIENTE",
            "PENDIENTE MONTAJE",
            "PENDIENTE VISITA",
            "RADICADO",
            "REVISADO",
        ]],
        null=True,
        blank=True,
        default="RADICADO",
    )
    avaluador_asig = models.ForeignKey(Avaluador, models.PROTECT, db_column="avaluador_asig", null=True, blank=True)
    causal_aplazamiento = models.TextField(choices=[(v, v) for v in ["DESISTIDO","PENDIENTE DOCUMENTACION"]], null=True, blank=True)
    observacion = models.TextField(null=True, blank=True)
    fecha_asig_ava = models.DateField(null=True, blank=True)
    fecha_visita = models.DateField(null=True, blank=True)
    fecha_entrega_ava = models.DateField(null=True, blank=True)
    fecha_entrega_doc = models.DateField(null=True, blank=True)
    fecha_revision = models.DateField(null=True, blank=True)
    producto = models.ForeignKey(Producto, models.PROTECT, db_column="producto_id", null=True, blank=True)

    class Meta:
        managed = False
        db_table = "avaluo"
        verbose_name = "avalúo"
        verbose_name_plural = "avalúos"

    def __str__(self):
        return f"Avalúo {self.pk}"


class AvaluoHistorial(models.Model):
    ACCIONES = [
        ("RADICACION", "Radicación"),
        ("EDICION_RADICACION", "Edición de radicación"),
        ("ENVIO_ASIGNACION", "Envío a asignación"),
        ("ASIGNACION_AVALUADOR", "Asignación de avaluador"),
        ("ENVIO_REVISION", "Envío a revisión"),
        ("DICTAMEN_REVISOR", "Decisión del revisor"),
        ("ENTREGA_CLIENTE", "Envío al cliente"),
        ("RESTAURACION", "Restauración de versión"),
    ]

    id = models.BigAutoField(primary_key=True)
    avaluo_id = models.BigIntegerField()
    usuario_id = models.BigIntegerField(null=True, blank=True)
    usuario_nombre = models.CharField(max_length=150)
    accion = models.CharField(max_length=32, choices=ACCIONES)
    creado_en = models.DateTimeField(default=now)
    datos_antes = models.JSONField(null=True, blank=True)
    datos_despues = models.JSONField()
    restauracion_de = models.BigIntegerField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "avaluo_historial"
        ordering = ["-creado_en", "-pk"]
        indexes = [
            models.Index(
                fields=["avaluo_id", "-creado_en", "-id"],
                name="avaluo_hist_idx",
            ),
        ]


class Oferta(models.Model):
    id = models.BigAutoField(primary_key=True)
    fecha_consulta = models.DateField(auto_now_add=True)
    link_oferta = models.TextField(null=True, blank=True)
    precio_venta = NumericField(db_column="pecio_venta", null=True, blank=True)
    precio_negociado = NumericField(db_column="precio_negocio", null=True, blank=True)
    foto = models.BinaryField(null=True, blank=True)
    porcentaje_negociado = models.FloatField(null=True, blank=True, help_text="Porcentaje de negociación calculado automáticamente")
    
    class Meta:
        managed = False
        db_table = "oferta"
        verbose_name = "oferta"
        verbose_name_plural = "ofertas"
        
    def definir_porcentaje_negociado(self):
        if self.precio_venta is not None and self.precio_venta > 0 and self.precio_negociado is not None:
            self.porcentaje_negociado = float(
                (self.precio_venta - self.precio_negociado) / self.precio_venta * 100
            )
        else:
            self.porcentaje_negociado = None
        return self.porcentaje_negociado    
            
            
    def __str__(self):
        return f"{self.link_oferta} · {self.precio_venta} · {self.precio_negociado} · {self.porcentaje_negociado}"
    
    
    
class rel_avaluo_oferta(models.Model):
    id = models.BigAutoField(primary_key=True)
    avaluo_id = models.ForeignKey(Avaluo, models.PROTECT, db_column="avaluo_id", null=True, blank=True)
    oferta_id = models.ForeignKey(Oferta, models.PROTECT, db_column="oferta_id", null=True, blank=True)

    class Meta:
        managed = False
        db_table = "rel_avaluo_oferta"
        verbose_name = "relación avalúo–oferta"
        verbose_name_plural = "relaciones avalúo–oferta"

    def __str__(self):
        return f"{self.avaluo_id} · {self.oferta_id}"    