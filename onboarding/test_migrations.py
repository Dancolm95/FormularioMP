from datetime import date

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class RemoveDependentsMigrationTests(TransactionTestCase):
    def test_removal_preserves_other_records_and_audit_changes(self):
        previous = [("onboarding", "0004_unique_employee_contacts")]
        current = [("onboarding", "0005_remove_dependents")]
        latest = MigrationExecutor(connection).loader.graph.leaf_nodes("onboarding")
        try:
            MigrationExecutor(connection).migrate(previous)
            executor = MigrationExecutor(connection)
            # Only onboarding was rolled back; built-in apps retain their latest schema.
            targets = [node for node in executor.loader.graph.leaf_nodes() if node[0] != "onboarding"]
            old_apps = executor.loader.project_state(targets + previous).apps
            Employee = old_apps.get_model("onboarding", "Employee")
            Dependent = old_apps.get_model("onboarding", "Dependent")
            PaymentAccount = old_apps.get_model("onboarding", "PaymentAccount")
            FamilyMember = old_apps.get_model("onboarding", "FamilyMember")
            ReviewEvent = old_apps.get_model("onboarding", "ReviewEvent")
            CatalogOption = old_apps.get_model("onboarding", "CatalogOption")
            ContentType = old_apps.get_model("contenttypes", "ContentType")
            Permission = old_apps.get_model("auth", "Permission")
            User = old_apps.get_model("auth", "User")
            actor = User.objects.create(username="migration_hr")
            person = Employee.objects.create(
                document_type="DNI", document_number="00000001", phone="999888777",
                email="migration@example.test", given_names="PREVIO",
                birth_date=date(1990, 1, 1), disability=False, status="aprobado",
                cuspp="CUSPP12345", pension_commission="Flujo",
            )
            dependent = Dependent.objects.create(
                employee=person, document_type="DNI", document_number="00000002",
                given_names="DATO A BORRAR", birth_date=date(2015, 1, 1), disability=False,
            )
            account = PaymentAccount.objects.create(
                employee=person, kind="SALARIO", bank="Banco",
                account_number="001234567890", cci="0" * 20, currency="Soles",
            )
            family = FamilyMember.objects.create(
                employee=person, relationship="Madre", full_name="FAMILIAR CONSERVADO",
                lives_with_employee=True, financially_dependent=False,
            )
            unrelated_changes = {
                "address": {"antes": "Anterior", "después": "Nueva"},
                "family_members": {"antes": [], "después": [{"id": str(family.pk)}]},
            }
            dependent_change = {
                "antes": [], "después": [{"id": str(dependent.pk), "given_names": dependent.given_names}],
            }
            mixed_event = ReviewEvent.objects.create(
                employee=person, actor=actor, action="edición",
                changes={**unrelated_changes, "dependents": dependent_change},
            )
            only_event = ReviewEvent.objects.create(
                employee=person, actor=actor, action="edición",
                changes={"dependents": dependent_change},
            )
            unchanged_event = ReviewEvent.objects.create(
                employee=person, action="cambio de estado",
                changes={"estado": {"antes": "pendiente", "después": "aprobado"}},
            )
            for category in ("relationship", "supporting_document", "family_relationship", "health_plan"):
                CatalogOption.objects.create(category=category, label="Opción de prueba")
            content_type, _ = ContentType.objects.get_or_create(app_label="onboarding", model="dependent")
            permission, _ = Permission.objects.get_or_create(
                content_type=content_type, codename="add_dependent", defaults={"name": "Can add dependent"},
            )
            actor.user_permissions.add(permission)
            self.assertIn("onboarding_dependent", connection.introspection.table_names())

            MigrationExecutor(connection).migrate(current)
            new_apps = MigrationExecutor(connection).loader.project_state(current).apps
            self.assertNotIn("onboarding_dependent", connection.introspection.table_names())
            with self.assertRaises(LookupError):
                new_apps.get_model("onboarding", "Dependent")
            employee = new_apps.get_model("onboarding", "Employee").objects.get(pk=person.pk)
            self.assertEqual(employee.given_names, "PREVIO")
            self.assertEqual(employee.status, "aprobado")
            self.assertEqual(employee.cuspp, "CUSPP12345")
            self.assertEqual(employee.pension_commission, "Flujo")
            self.assertEqual(employee.updated_at, person.updated_at)
            self.assertEqual(new_apps.get_model("onboarding", "PaymentAccount").objects.get(pk=account.pk).account_number, "001234567890")
            self.assertEqual(new_apps.get_model("onboarding", "FamilyMember").objects.get(pk=family.pk).full_name, "FAMILIAR CONSERVADO")
            events = new_apps.get_model("onboarding", "ReviewEvent").objects
            self.assertEqual(events.count(), 3)
            mixed = events.get(pk=mixed_event.pk)
            self.assertEqual(mixed.changes, unrelated_changes)
            self.assertEqual(mixed.created_at, mixed_event.created_at)
            self.assertEqual(mixed.actor_id, actor.pk)
            self.assertEqual(mixed.employee_id, person.pk)
            self.assertEqual(mixed.action, "edición")
            self.assertEqual(events.get(pk=only_event.pk).changes, {})
            self.assertEqual(events.get(pk=unchanged_event.pk).changes, unchanged_event.changes)
            catalogs = new_apps.get_model("onboarding", "CatalogOption").objects
            self.assertFalse(catalogs.filter(category__in=("relationship", "supporting_document")).exists())
            self.assertEqual(set(catalogs.values_list("category", flat=True)), {"family_relationship", "health_plan"})
            self.assertFalse(ContentType.objects.filter(pk=content_type.pk).exists())
            self.assertFalse(Permission.objects.filter(pk=permission.pk).exists())
            self.assertFalse(actor.user_permissions.filter(pk=permission.pk).exists())
        finally:
            MigrationExecutor(connection).migrate(latest)


class RegistrationTypeMigrationTests(TransactionTestCase):
    def test_existing_records_become_planilla_without_changing_answers_or_state(self):
        previous = [("onboarding", "0005_remove_dependents")]
        latest = MigrationExecutor(connection).loader.graph.leaf_nodes("onboarding")
        try:
            MigrationExecutor(connection).migrate(previous)
            old_apps = MigrationExecutor(connection).loader.project_state(previous).apps
            Employee = old_apps.get_model("onboarding", "Employee")
            fields = [field.name for field in Employee._meta.fields]
            for index, (version, disability, status) in enumerate(((1, False, "pendiente"), (2, True, "aprobado")), start=1):
                Employee.objects.create(
                    document_type="DNI", document_number=f"{index:08d}",
                    birth_date=date(1990, 1, 1), form_version=version,
                    disability=disability, status=status, cuspp="CUSPP12345",
                    pension_commission="Flujo", pension_regime="AFP Integra",
                )
            before = list(Employee.objects.order_by("pk").values(*fields))
            MigrationExecutor(connection).migrate(latest)
            current = MigrationExecutor(connection).loader.project_state(latest).apps
            Employee = current.get_model("onboarding", "Employee")
            self.assertEqual(list(Employee.objects.order_by("pk").values(*fields)), before)
            self.assertEqual(set(Employee.objects.values_list("registration_type", flat=True)), {"planilla"})
            self.assertFalse(current.get_model("onboarding", "ApplicantAttachment").objects.exists())
            field = Employee._meta.get_field("registration_type")
            self.assertEqual(field.choices, [("planilla", "Planilla"), ("temporal", "Temporal")])
            self.assertTrue(Employee._meta.get_field("disability").null)
        finally:
            MigrationExecutor(connection).migrate(latest)
