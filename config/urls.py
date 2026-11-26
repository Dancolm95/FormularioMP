from django.urls import path

from onboarding import views

urlpatterns = [
    path("", views.home, name="home"),
    path("registro/", views.register, name="register"),
    path("registro/gracias/", views.thanks, name="thanks"),
    path("ubicaciones/", views.locations, name="locations"),
    path("rrhh/ingresar/", views.hr_login, name="rrhh_login"),
    path("rrhh/salir/", views.hr_logout, name="rrhh_logout"),
    path("rrhh/", views.hr_list, name="rrhh_list"),
    path("rrhh/exportar/", views.export_xlsx, name="export_xlsx"),
    path("rrhh/<uuid:pk>/", views.hr_detail, name="rrhh_detail"),
    path("rrhh/<uuid:pk>/editar/", views.hr_edit, name="rrhh_edit"),
    path("rrhh/<uuid:pk>/estado/", views.hr_status, name="rrhh_status"),
]
