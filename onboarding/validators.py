"""Shared input rules for public registration and HR editing."""
import re
import unicodedata
from calendar import monthrange
from datetime import timedelta

from django import forms
from django.utils import timezone


NAME_MESSAGE = "Use solo letras, espacios, apóstrofos y guiones."
PHONE_MESSAGE = "Ingrese un celular de 9 dígitos que empiece en 9; puede anteponer +51."
MEASURE_LIMITS = {"height_cm": (120, 230), "weight_kg": (40, 120)}


def validate_name(value):
    if not value:
        return
    value = unicodedata.normalize("NFC", value)
    if not any(c.isalpha() for c in value) or any(
        not (c.isalpha() or unicodedata.category(c).startswith("M") or c in " '-’")
        for c in value
    ):
        raise forms.ValidationError(NAME_MESSAGE)


def validate_text(value):
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs") and c not in "\n\r\t" for c in value):
        raise forms.ValidationError("El texto contiene caracteres de control no permitidos.")


def validate_phone(value):
    value = (value or "").strip()
    if not re.fullmatch(r"(?:\+51[ -]*)?9(?:[ -]*[0-9]){8}", value):
        raise forms.ValidationError(PHONE_MESSAGE)
    return re.sub(r"[ -]", "", value).removeprefix("+51")


def birth_date_limits():
    today = timezone.localdate()

    def years_ago(years):
        year = today.year - years
        return today.replace(year=year, day=min(today.day, monthrange(year, today.month)[1]))

    return years_ago(61) + timedelta(days=1), years_ago(18)


def validate_employee_birth_date(value):
    today = timezone.localdate()
    age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
    if not 18 <= age <= 60:
        raise forms.ValidationError("El colaborador debe tener entre 18 y 60 años cumplidos.")
    return value


class InputRulesMixin:
    """Apply text rules and expose metadata for equivalent browser feedback."""
    name_fields = ("paternal_surname", "maternal_surname", "given_names", "emergency_name", "full_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.configure_input_rules()

    def configure_input_rules(self):
        for name, field in self.fields.items():
            if (isinstance(field, forms.CharField)
                    and name not in getattr(self, "catalog_fields", {})
                    and name not in ("department", "province", "district")):
                field.validators.append(validate_text)
                field.widget.attrs["data-validate-text"] = "true"
            if name in self.name_fields:
                field.validators.append(validate_name)
                field.widget.attrs.update({"data-validate-name": "true", "data-rule-message": NAME_MESSAGE})
                field.help_text = NAME_MESSAGE


def configure_phone(field):
    field.widget.attrs.update({
        "type": "tel", "inputmode": "tel", "data-validate-phone": "true",
        "data-rule-message": PHONE_MESSAGE,
    })
    field.help_text = PHONE_MESSAGE
