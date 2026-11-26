import re

from django.db import migrations, models
from django.db.models.functions import Lower


def normalize_contacts(apps, schema_editor):
    Employee = apps.get_model("onboarding", "Employee")
    database = schema_editor.connection.alias
    seen_phones = set()
    seen_emails = set()
    duplicate_types = set()

    for phone, email in Employee.objects.using(database).values_list("phone", "email").iterator():
        normalized_phone = re.sub(r"\D", "", phone or "")
        normalized_email = (email or "").strip().lower()
        if normalized_phone in seen_phones and normalized_phone:
            duplicate_types.add("teléfonos")
        if normalized_email in seen_emails and normalized_email:
            duplicate_types.add("correos")
        seen_phones.add(normalized_phone)
        seen_emails.add(normalized_email)

    if duplicate_types:
        names = " y ".join(sorted(duplicate_types))
        raise RuntimeError(
            f"Hay {names} personales repetidos. Corrija esos registros antes de aplicar la migración."
        )

    for employee in Employee.objects.using(database).only("id", "phone", "email").iterator():
        phone = re.sub(r"\D", "", employee.phone or "")
        email = (employee.email or "").strip().lower()
        if phone != employee.phone or email != employee.email:
            Employee.objects.using(database).filter(pk=employee.pk).update(phone=phone, email=email)


class Migration(migrations.Migration):
    dependencies = [("onboarding", "0003_employee_essalud_vida_optional")]

    operations = [
        migrations.RunPython(normalize_contacts, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="employee",
            constraint=models.UniqueConstraint(
                fields=("phone",),
                condition=~models.Q(phone=""),
                name="unique_employee_phone",
            ),
        ),
        migrations.AddConstraint(
            model_name="employee",
            constraint=models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="unique_employee_email_ci",
            ),
        ),
    ]
