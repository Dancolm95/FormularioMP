from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("onboarding", "0007_applicant_attachments")]

    operations = [
        migrations.AlterField(
            model_name="applicantattachment",
            name="category",
            field=models.CharField(
                choices=[
                    ("identity", "Documento de identidad"),
                    ("identity_reverse", "Reverso del documento de identidad"),
                    ("cv", "Currículum vitae (CV)"),
                    ("cul", "Certificado Único Laboral (CUL)"),
                    ("photo", "Foto del colaborador"),
                    ("spouse", "DNI del cónyuge"),
                    ("children", "DNI de hijo/a"),
                ],
                max_length=16,
            ),
        ),
    ]
