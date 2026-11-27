from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("onboarding", "0005_remove_dependents")]

    operations = [
        migrations.AddField(
            model_name="employee",
            name="registration_type",
            field=models.CharField(
                choices=[("planilla", "Planilla"), ("temporal", "Temporal")],
                default="planilla", max_length=8,
            ),
        ),
        migrations.AlterField(
            model_name="employee",
            name="disability",
            field=models.BooleanField(blank=True, null=True),
        ),
    ]
