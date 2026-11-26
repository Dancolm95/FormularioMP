import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from .models import Employee


def safe_excel(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def append_row(sheet, values):
    result = []
    for value in values:
        value = safe_excel(value)
        cell = WriteOnlyCell(sheet, value=value)
        if isinstance(value, str):
            cell.number_format = "@"
        result.append(cell)
    sheet.append(result)


def build_export():
    workbook = Workbook(write_only=True)
    people = workbook.create_sheet("Colaboradores")
    accounts = workbook.create_sheet("Cuentas")
    dependents = workbook.create_sheet("Derechohabientes")
    append_row(
        people,
        [
            "ID",
            "Estado",
            "Fecha de envío",
            "Fecha de aprobación",
            "Tipo documento",
            "Número documento",
            "Apellido paterno",
            "Apellido materno",
            "Nombres",
            "Nombre completo",
            "Sexo",
            "Nacionalidad",
            "Nacimiento",
            "Edad",
            "Mes cumpleaños",
            "Estado civil",
            "Teléfono",
            "Correo",
            "Situación educativa",
            "Carrera",
            "Institución",
            "Tipo centro",
            "Año egreso",
            "Plan salud",
            "Régimen pensionario",
            "Comisión AFP",
            "CUSPP",
            "EsSalud +Vida",
            "Discapacidad",
            "Departamento",
            "Provincia",
            "Distrito",
            "Dirección",
            "Referencia",
            "Talla polo",
            "Talla casaca/chaleco",
            "Talla guantes",
            "Talla pantalón",
            "Talla zapatos",
            "Contacto emergencia",
            "Parentesco emergencia",
            "Teléfono emergencia",
            "Nota RR. HH.",
        ],
    )
    append_row(
        accounts,
        [
            "ID",
            "ID colaborador",
            "Estado colaborador",
            "Tipo pago",
            "Banco",
            "Tipo cuenta",
            "Número cuenta",
            "CCI",
            "Moneda",
            "Activo",
        ],
    )
    append_row(
        dependents,
        [
            "ID",
            "ID colaborador",
            "Estado colaborador",
            "Tipo documento",
            "Número documento",
            "Apellido paterno",
            "Apellido materno",
            "Nombres",
            "Nombre completo",
            "Sexo",
            "Nacionalidad",
            "Nacimiento",
            "Edad",
            "Vínculo familiar",
            "Documento sustento",
            "Plan salud",
            "Discapacidad",
            "Departamento",
            "Provincia",
            "Distrito",
            "Dirección",
            "Referencia",
            "Activo",
        ],
    )
    for person in (
        Employee.objects.order_by("created_at")
        .prefetch_related("accounts", "dependents")
        .iterator(chunk_size=100)
    ):
        append_row(
            people,
            [
                str(person.id),
                person.status,
                timezone.localtime(person.created_at).replace(tzinfo=None),
                timezone.localtime(person.approved_at).replace(tzinfo=None)
                if person.approved_at
                else None,
                person.document_type,
                person.document_number,
                person.paternal_surname,
                person.maternal_surname,
                person.given_names,
                person.full_name,
                person.sex,
                person.nationality,
                person.birth_date,
                person.age,
                person.birthday_month,
                person.marital_status,
                person.phone,
                person.email,
                person.education_level,
                person.career,
                person.institution,
                person.training_center_type,
                person.graduation_year,
                person.health_plan,
                person.pension_regime,
                person.pension_commission,
                person.cuspp,
                "Sí" if person.essalud_vida else "No",
                "Sí" if person.disability else "No",
                person.department,
                person.province,
                person.district,
                person.address,
                person.address_reference,
                person.shirt_size,
                person.jacket_size,
                person.glove_size,
                person.pants_size,
                person.shoe_size,
                person.emergency_name,
                person.emergency_relationship,
                person.emergency_phone,
                person.review_note,
            ],
        )
        for account in person.accounts.all():
            append_row(
                accounts,
                [
                    str(account.id),
                    str(person.id),
                    person.status,
                    account.kind,
                    account.bank,
                    account.account_type,
                    account.account_number,
                    account.cci,
                    account.currency,
                    "Sí" if account.active else "No",
                ],
            )
        for dep in person.dependents.all():
            append_row(
                dependents,
                [
                    str(dep.id),
                    str(person.id),
                    person.status,
                    dep.document_type,
                    dep.document_number,
                    dep.paternal_surname,
                    dep.maternal_surname,
                    dep.given_names,
                    dep.full_name,
                    dep.sex,
                    dep.nationality,
                    dep.birth_date,
                    dep.age,
                    dep.relationship,
                    dep.supporting_document,
                    dep.health_plan,
                    "Sí" if dep.disability else "No",
                    dep.department,
                    dep.province,
                    dep.district,
                    dep.address,
                    dep.address_reference,
                    "Sí" if dep.active else "No",
                ],
            )
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
