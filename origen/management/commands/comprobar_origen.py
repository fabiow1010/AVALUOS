from django.apps import apps
from django.core.management import BaseCommand, CommandError
from django.db import connections, transaction


class Command(BaseCommand):
    help = "Comprueba el esquema y las columnas ORM mediante consultas de lectura."

    def handle(self, **options):
        db = connections["origen"]
        if db.vendor != "postgresql":
            raise CommandError("Configura la conexión PostgreSQL para comprobar el origen.")
        with transaction.atomic(using="origen"):
            with db.cursor() as cursor:
                cursor.execute("SELECT current_schema()")
                if cursor.fetchone()[0] != "avaluos":
                    raise CommandError("El esquema visible no es avaluos.")
                cursor.execute("SELECT to_regclass('avaluos.avaluo_historial')")
                if cursor.fetchone()[0] is None:
                    raise CommandError(
                        "No existe avaluos.avaluo_historial. Ejecuta el SQL de "
                        "origen/sql/avaluo_historial.sql en Supabase antes de "
                        "comprobar la conexión."
                    )
            for model in apps.get_app_config("origen").get_models():
                list(model.objects.values_list()[:1])
                self.stdout.write(f"{model._meta.db_table}: lectura correcta")
