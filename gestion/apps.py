from django.apps import AppConfig
from django.db.models.signals import post_migrate


def perfiles_iniciales(sender, using, **kwargs):
    if using != "default" or sender.label not in {"gestion", "origen", "auth"}:
        return
    from django.contrib.auth.models import Group, Permission
    from django.contrib.auth.management import create_permissions
    create_permissions(sender, verbosity=0, using=using)
    for nombre in ("Administrador", "Recepción", "Revisor", "Avaluador"):
        grupo, _ = Group.objects.get_or_create(name=nombre)
        if nombre == "Administrador":
            grupo.permissions.add(*Permission.objects.filter(
                content_type__app_label__in=["auth", "gestion", "origen"]
            ).exclude(codename__startswith="delete_"))


class GestionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gestion"

    def ready(self):
        post_migrate.connect(perfiles_iniciales)
