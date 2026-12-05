from django.contrib import admin
from .models import Avaluador, Avaluo, Cliente, Entidad, Producto, Relacion


@admin.register(Avaluador, Cliente, Entidad, Producto, Relacion, Avaluo)
class CatalogoAdmin(admin.ModelAdmin):
    list_per_page = 30
    actions = None

    def get_list_display(self, request):
        return [field.name for field in self.model._meta.concrete_fields][:6]

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return self.model != Avaluo and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.model != Avaluo and super().has_change_permission(request, obj)
