from django.conf import settings
from django.db import models


class VinculoAvaluador(models.Model):
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, models.CASCADE)
    t_id = models.PositiveIntegerField("Identificador del avaluador (t_id)", unique=True)

    class Meta:
        verbose_name = "vínculo de avaluador"
        verbose_name_plural = "vínculos de avaluador"

    def __str__(self):
        return f"{self.usuario} · {self.t_id}"

