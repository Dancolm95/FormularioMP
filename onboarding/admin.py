from django.contrib import admin

from .models import (
    CatalogOption,
    Employee,
    Location,
    PaymentAccount,
    ReviewEvent,
)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("full_name", "document_number", "registration_type", "status", "created_at")
    search_fields = ("document_number", "given_names", "paternal_surname")
    readonly_fields = ("registration_type", "created_at", "updated_at", "approved_at")


admin.site.register([PaymentAccount, CatalogOption, Location, ReviewEvent])
