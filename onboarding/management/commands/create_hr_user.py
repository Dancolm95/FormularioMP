from getpass import getpass

from django.contrib.auth import get_user_model, password_validation
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Crea un usuario de RR. HH. con acceso al panel, sin privilegios de superusuario."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--email", default="")

    def handle(self, *args, **options):
        model = get_user_model()
        username = options["username"].strip()
        if not username or model.objects.filter(username=username).exists():
            raise CommandError("El usuario está vacío o ya existe.")
        password = getpass("Contraseña: ")
        confirmation = getpass("Repita la contraseña: ")
        if password != confirmation:
            raise CommandError("Las contraseñas no coinciden.")
        user = model(username=username, email=options["email"], is_staff=True)
        try:
            password_validation.validate_password(password, user)
        except Exception as exc:
            raise CommandError(str(exc)) from exc
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Usuario RR. HH. creado: {username}"))
