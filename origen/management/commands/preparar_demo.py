from django.core.management import BaseCommand, CommandError
from django.db import connections, transaction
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


class Command(BaseCommand):
    help = "Inicializa un catálogo de prueba en SQLite local."

    def handle(self, **options):
        db = connections["origen"]
        if db.vendor != "sqlite":
            raise CommandError("La demo solo se inicializa en SQLite.")
        existentes = db.introspection.table_names()
        with db.schema_editor() as editor:
            for modelo in (
                Avaluador,
                Cliente,
                Entidad,
                Producto,
                Relacion,
                Avaluo,
                AvaluoHistorial,
                Oferta,
                rel_avaluo_oferta,
            ):
                if modelo._meta.db_table not in existentes:
                    editor.create_model(modelo)
        with transaction.atomic(using="origen"):
            Avaluador.objects.get_or_create(raa="DEMO-01", defaults={"nombre": "Avaluador de prueba"})
            Cliente.objects.get_or_create(nombre="Cliente de prueba")
            entidad, _ = Entidad.objects.get_or_create(nombre="PARTICULAR")
            producto, _ = Producto.objects.get_or_create(producto="AVALUO")
            Relacion.objects.get_or_create(entidad=entidad, producto=producto)
        self.stdout.write("Catálogo de prueba disponible.")
