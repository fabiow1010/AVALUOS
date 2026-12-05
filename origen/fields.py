from decimal import Decimal
from django import forms
from django.db import models


class NumericField(models.Field):
    """PostgreSQL numeric sin precisión ni escala declaradas."""

    def db_type(self, connection):
        return "numeric" if connection.vendor == "postgresql" else "text"

    def to_python(self, value):
        return None if value is None else Decimal(str(value))

    def from_db_value(self, value, expression, connection):
        return self.to_python(value)

    def get_prep_value(self, value):
        return None if value is None else str(self.to_python(value))

    def formfield(self, **kwargs):
        return super().formfield(form_class=forms.DecimalField, **kwargs)
