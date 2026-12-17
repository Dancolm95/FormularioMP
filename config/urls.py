from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import path

from onboarding import views
from onboarding.models import Employee


def favicon(_request):
    return redirect(f"{static('brand/favicon.ico')}?v=2")


urlpatterns = [
    path("", views.home, name="home"),
    path("favicon.ico", favicon, name="favicon"),
    path("registro/", views.register, name="register"),
    path("registro/temporal/", views.register,
         {"registration_type": Employee.RegistrationType.TEMPORAL}, name="register_temporary"),
    path("registro/gracias/", views.thanks, name="thanks"),
    path("ubicaciones/", views.locations, name="locations"),
    path("rrhh/ingresar/", views.hr_login, name="rrhh_login"),
    path("rrhh/salir/", views.hr_logout, name="rrhh_logout"),
    path("rrhh/", views.hr_list, name="rrhh_list"),
    path("rrhh/exportar/", views.export_xlsx, name="export_xlsx"),
    path("rrhh/exportar/temporales/", views.export_xlsx,
         {"registration_type": Employee.RegistrationType.TEMPORAL}, name="export_temporary_xlsx"),
    path("rrhh/<uuid:pk>/", views.hr_detail, name="rrhh_detail"),
    path("rrhh/<uuid:pk>/adjuntos/<uuid:attachment_id>/", views.hr_download_attachment, name="rrhh_download_attachment"),
    path("rrhh/<uuid:pk>/adjuntos/<uuid:attachment_id>/foto/", views.hr_preview_photo, name="rrhh_preview_photo"),
    path("rrhh/<uuid:pk>/editar/", views.hr_edit, name="rrhh_edit"),
    path("rrhh/<uuid:pk>/estado/", views.hr_status, name="rrhh_status"),
]
