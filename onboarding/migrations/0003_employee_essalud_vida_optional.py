from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("onboarding", "0002_employee_allergies_detail_employee_blood_group_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="employee",
            name="essalud_vida",
            field=models.BooleanField(blank=True, null=True),
        ),
    ]
