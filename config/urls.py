from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from gestion import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("ingresar/", auth.LoginView.as_view(), name="login"),
    path("salir/", auth.LogoutView.as_view(), name="logout"),
    path("", views.inicio, name="inicio"),
    path("expedientes/productos/", views.productos_por_entidad, name="productos_por_entidad"),
    path("expedientes/nuevo/", views.nuevo, name="nuevo"),
    path("expedientes/<int:pk>/editar/", views.editar, name="editar"),
    path("expedientes/<int:pk>/historial/", views.historial_avaluo, name="historial_avaluo"),
    path("expedientes/<int:pk>/ofertas/<int:oferta_pk>/foto/", views.foto_oferta, name="foto_oferta"),
    path("expedientes/<int:pk>/", views.detalle, name="detalle"),
    path("mercado/", views.mercado, name="mercado"),
]
