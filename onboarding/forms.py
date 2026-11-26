import re

from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from .models import CatalogOption, Dependent, Employee, Location, PaymentAccount

YES_NO = (("", "Seleccione"), ("true", "Sí"), ("false", "No"))


def catalog_choices(category):
    return [("", "Seleccione")] + [
        (x, x)
        for x in CatalogOption.objects.filter(
            category=category, active=True
        ).values_list("label", flat=True)
    ]


def validate_document(document_type, number):
    number = re.sub(r"\s+", "", (number or "")).upper()
    if document_type == "DNI" and not re.fullmatch(r"\d{8}", number):
        raise forms.ValidationError("El DNI debe tener 8 dígitos.")
    if document_type != "DNI" and not re.fullmatch(r"[A-Z0-9-]{4,24}", number):
        raise forms.ValidationError("Ingrese un número de documento válido.")
    return number


def validate_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) < 7:
        raise forms.ValidationError("Ingrese un teléfono válido.")
    return digits


class CatalogLocationMixin:
    catalog_fields = {}

    def setup_options(self):
        for field, category in self.catalog_fields.items():
            self.fields[field].widget = forms.Select(choices=catalog_choices(category))
        selected_department = (
            self.data.get(self.add_prefix("department"))
            if self.is_bound
            else getattr(self.instance, "department", "")
        )
        selected_province = (
            self.data.get(self.add_prefix("province"))
            if self.is_bound
            else getattr(self.instance, "province", "")
        )
        departments = (
            Location.objects.order_by("department")
            .values_list("department", flat=True)
            .distinct()
        )
        provinces = (
            Location.objects.filter(department=selected_department)
            .order_by("province")
            .values_list("province", flat=True)
            .distinct()
            if selected_department
            else []
        )
        districts = (
            Location.objects.filter(
                department=selected_department, province=selected_province
            )
            .order_by("district")
            .values_list("district", flat=True)
            .distinct()
            if selected_province
            else []
        )
        for name, options in [
            ("department", departments),
            ("province", provinces),
            ("district", districts),
        ]:
            self.fields[name].widget = forms.Select(
                choices=[("", "Seleccione")] + [(x, x) for x in options]
            )

    def clean(self):
        data = super().clean()
        if all(data.get(x) for x in ("department", "province", "district")):
            if not Location.objects.filter(
                department=data["department"],
                province=data["province"],
                district=data["district"],
            ).exists():
                self.add_error("district", "Seleccione una ubicación válida.")
        for field, category in self.catalog_fields.items():
            value = data.get(field)
            if (
                value
                and not CatalogOption.objects.filter(
                    category=category, label=value, active=True
                ).exists()
            ):
                self.add_error(field, "Seleccione una opción válida.")
        return data


class EmployeeForm(CatalogLocationMixin, forms.ModelForm):
    essalud_vida = forms.TypedChoiceField(
        label="Aporta a EsSalud +Vida", choices=YES_NO, coerce=lambda x: x == "true",
        required=False, empty_value=None,
    )
    disability = forms.TypedChoiceField(
        label="En situación de discapacidad",
        choices=YES_NO,
        coerce=lambda x: x == "true",
    )
    birth_date = forms.DateField(
        label="Fecha de nacimiento",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    catalog_fields = {
        "document_type": "document_type",
        "sex": "sex",
        "nationality": "nationality",
        "marital_status": "marital_status",
        "education_level": "education_level",
        "training_center_type": "training_center_type",
        "health_plan": "health_plan",
        "pension_regime": "pension_regime",
        "pension_commission": "pension_commission",
        "shirt_size": "uniform_alpha",
        "jacket_size": "uniform_alpha",
        "glove_size": "uniform_alpha",
        "pants_size": "uniform_pants",
        "shoe_size": "uniform_shoes",
    }

    class Meta:
        model = Employee
        fields = [
            "document_type",
            "document_number",
            "paternal_surname",
            "maternal_surname",
            "given_names",
            "sex",
            "nationality",
            "birth_date",
            "marital_status",
            "phone",
            "email",
            "education_level",
            "career",
            "institution",
            "training_center_type",
            "graduation_year",
            "health_plan",
            "pension_regime",
            "pension_commission",
            "cuspp",
            "essalud_vida",
            "disability",
            "department",
            "province",
            "district",
            "address",
            "address_reference",
            "shirt_size",
            "jacket_size",
            "glove_size",
            "pants_size",
            "shoe_size",
            "emergency_name",
            "emergency_relationship",
            "emergency_phone",
        ]
        labels = {
            "document_type": "Tipo de documento",
            "document_number": "Número de documento",
            "paternal_surname": "Apellido paterno",
            "maternal_surname": "Apellido materno (si aplica)",
            "given_names": "Nombres",
            "sex": "Sexo",
            "nationality": "Nacionalidad",
            "marital_status": "Estado civil",
            "phone": "Teléfono personal",
            "email": "Correo personal",
            "education_level": "Situación educativa",
            "career": "Carrera",
            "institution": "Institución",
            "training_center_type": "Tipo de centro de formación",
            "graduation_year": "Año de egreso",
            "health_plan": "Plan de salud",
            "pension_regime": "Régimen pensionario",
            "pension_commission": "Tipo de comisión AFP",
            "cuspp": "Código CUSPP",
            "department": "Departamento",
            "province": "Provincia",
            "district": "Distrito",
            "address": "Dirección",
            "address_reference": "Referencia (si existe)",
            "shirt_size": "Talla de polo",
            "jacket_size": "Talla de casaca/chaleco",
            "glove_size": "Talla de guantes",
            "pants_size": "Talla de pantalón",
            "shoe_size": "Talla de botas",
            "emergency_name": "Nombre del contacto de emergencia",
            "emergency_relationship": "Parentesco del contacto de emergencia",
            "emergency_phone": "Teléfono de emergencia",
        }
        widgets = {"email": forms.EmailInput(attrs={"autocomplete": "email"})}

    def __init__(self, *args, public=False, **kwargs):
        self.public = public
        super().__init__(*args, **kwargs)
        self.setup_options()
        for boolean_name in ('disability', 'essalud_vida'):
            if isinstance(self.initial.get(boolean_name), bool):
                self.initial[boolean_name] = 'true' if self.initial[boolean_name] else 'false'
        for name in (
            "education_level",
            "career",
            "institution",
            "training_center_type",
            "graduation_year",
            "pension_commission",
            "cuspp",
            "maternal_surname",
            "address_reference",
            "health_plan",
        ):
            self.fields[name].required = False
        self.fields["document_number"].widget.attrs["autocomplete"] = "off"
        if public:
            for name in ("health_plan", "pension_commission", "cuspp", "essalud_vida"):
                self.fields.pop(name)

    def clean_document_number(self):
        return validate_document(
            self.cleaned_data.get("document_type"),
            self.cleaned_data.get("document_number"),
        )

    def clean_birth_date(self):
        value = self.cleaned_data["birth_date"]
        if value >= timezone.localdate():
            raise forms.ValidationError("La fecha debe ser anterior a hoy.")
        return value

    def clean_phone(self):
        phone = validate_phone(self.cleaned_data["phone"])
        if not self.public and Employee.objects.filter(phone=phone).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Este teléfono personal ya está registrado.")
        return phone

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if not self.public and Employee.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Este correo personal ya está registrado.")
        return email

    def clean_emergency_phone(self):
        return validate_phone(self.cleaned_data["emergency_phone"])

    def clean(self):
        data = super().clean()
        level = data.get("education_level")
        if not level and any(
            data.get(x)
            for x in (
                "career",
                "institution",
                "training_center_type",
                "graduation_year",
            )
        ):
            self.add_error(
                "education_level",
                "Seleccione la situación educativa si completa estudios.",
            )
        if level and any(
            x in level.lower()
            for x in (
                "técnica",
                "superior",
                "universit",
                "bachiller",
                "titulado",
                "maestría",
                "doctorado",
            )
        ):
            for field in ("career", "institution", "training_center_type"):
                if not data.get(field):
                    self.add_error(
                        field, "Este dato corresponde a los estudios indicados."
                    )
        if "AFP" not in (data.get("pension_regime") or "").upper():
            data["pension_commission"] = ""
            data["cuspp"] = ""
        return data


class PaymentForm(forms.ModelForm):
    catalog_fields = {
        "bank": "bank",
        "account_type": "account_type",
        "currency": "currency",
    }

    class Meta:
        model = PaymentAccount
        fields = ["bank", "account_type", "account_number", "cci", "currency"]
        labels = {
            "bank": "Banco",
            "account_type": "Tipo de cuenta",
            "account_number": "Número de cuenta",
            "cci": "CCI",
            "currency": "Moneda",
        }

    def __init__(self, *args, optional=False, **kwargs):
        self.optional = optional
        super().__init__(*args, **kwargs)
        for field, category in self.catalog_fields.items():
            self.fields[field].widget = forms.Select(choices=catalog_choices(category))
        if optional:
            for field in self.fields.values():
                field.required = False
        self.fields["account_number"].widget.attrs["inputmode"] = "numeric"
        self.fields["cci"].widget.attrs["inputmode"] = "numeric"

    def clean(self):
        data = super().clean()
        present = [bool(data.get(x)) for x in self.fields]
        if self.optional and not any(present):
            return data
        for name in self.fields:
            if not data.get(name):
                self.add_error(name, "Complete este dato de la cuenta.")
        for name, category in self.catalog_fields.items():
            value = data.get(name)
            if (
                value
                and not CatalogOption.objects.filter(
                    category=category, label=value, active=True
                ).exists()
            ):
                self.add_error(name, "Seleccione una opción válida.")
        for name in ("account_number", "cci"):
            value = data.get(name, "")
            if value and not re.fullmatch(r"\d{6,40}", value):
                self.add_error(name, "Use solo dígitos; conserve los ceros iniciales.")
        return data

    @property
    def has_account(self):
        return bool(self.cleaned_data.get("bank")) if self.is_valid() else False


class DependentForm(CatalogLocationMixin, forms.ModelForm):
    disability = forms.TypedChoiceField(
        label="En situación de discapacidad",
        choices=YES_NO,
        coerce=lambda x: x == "true",
    )
    birth_date = forms.DateField(
        label="Fecha de nacimiento",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    catalog_fields = {
        "document_type": "document_type",
        "sex": "sex",
        "nationality": "nationality",
        "relationship": "relationship",
        "supporting_document": "supporting_document",
        "health_plan": "health_plan",
    }

    class Meta:
        model = Dependent
        fields = [
            "document_type",
            "document_number",
            "paternal_surname",
            "maternal_surname",
            "given_names",
            "sex",
            "nationality",
            "birth_date",
            "relationship",
            "supporting_document",
            "health_plan",
            "disability",
            "department",
            "province",
            "district",
            "address",
            "address_reference",
        ]
        labels = {
            "document_type": "Tipo de documento",
            "document_number": "Número de documento",
            "paternal_surname": "Apellido paterno",
            "maternal_surname": "Apellido materno (si aplica)",
            "given_names": "Nombres",
            "sex": "Sexo",
            "nationality": "Nacionalidad",
            "relationship": "Vínculo familiar",
            "supporting_document": "Tipo de documento de sustento",
            "health_plan": "Plan de salud",
            "department": "Departamento",
            "province": "Provincia",
            "district": "Distrito",
            "address": "Dirección",
            "address_reference": "Referencia (si existe)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_options()
        self.fields["maternal_surname"].required = False
        self.fields["address_reference"].required = False

    def clean_document_number(self):
        return validate_document(
            self.cleaned_data.get("document_type"),
            self.cleaned_data.get("document_number"),
        )

    def clean_birth_date(self):
        value = self.cleaned_data["birth_date"]
        if value >= timezone.localdate():
            raise forms.ValidationError("La fecha debe ser anterior a hoy.")
        return value


DependentFormSet = inlineformset_factory(
    Employee,
    Dependent,
    form=DependentForm,
    extra=0,
    can_delete=True,
    min_num=0,
    validate_min=False,
)
