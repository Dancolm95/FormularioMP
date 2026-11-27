from django.db import migrations, models
from django.db.models.expressions import RawSQL


def remove_dependent_data(apps, schema_editor):
    database = schema_editor.connection.alias
    ReviewEvent = apps.get_model("onboarding", "ReviewEvent")
    CatalogOption = apps.get_model("onboarding", "CatalogOption")
    ContentType = apps.get_model("contenttypes", "ContentType")

    # Remove only this snapshot key; preserve other changes and event metadata.
    ReviewEvent.objects.using(database).filter(changes__has_key="dependents").update(
        changes=RawSQL("changes - %s::text", ["dependents"], output_field=models.JSONField())
    )
    CatalogOption.objects.using(database).filter(
        category__in=("relationship", "supporting_document")
    ).delete()
    # Also retire the model's permissions and their group/user assignments.
    ContentType.objects.using(database).filter(app_label="onboarding", model="dependent").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("onboarding", "0004_unique_employee_contacts"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        # Reversing can recreate the schema, but cannot recover deleted data.
        migrations.RunPython(remove_dependent_data, migrations.RunPython.noop),
        migrations.DeleteModel(name="Dependent"),
    ]
