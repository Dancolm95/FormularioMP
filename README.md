# Formulario de alta de colaboradores

Aplicación Django para registrar nuevos colaboradores desde un ordenador. El formulario público solo crea solicitudes. RR. HH. revisa, corrige, observa o aprueba desde `/rrhh/` y descarga un Excel con todos los estados.

## Organización del código

- `onboarding/models.py`: tablas y relaciones de PostgreSQL.
- `onboarding/forms.py`: campos y validaciones del formulario.
- `onboarding/views.py`: envío público y flujo de RR. HH.
- `onboarding/exporting.py`: generación del Excel.
- `templates/onboarding/`: pantallas y componentes reutilizables; `static/`: estilos e interacción de ubicaciones y familiares.
- `onboarding/tests.py`: pruebas de registro, revisión, sesiones y exportación.

## Desarrollo local

Requiere Docker Compose. El archivo de referencia con datos históricos **no** forma parte de la aplicación; solo se incluyeron catálogos y ubicaciones derivados de su hoja `Listas`.

```sh
cp .env.example .env
docker compose build
docker compose up -d db
docker compose run --rm web python manage.py migrate --noinput
docker compose run --rm web python manage.py seed_catalogs
docker compose run --rm -it web python manage.py create_hr_user rrhh
docker compose up -d web
```

Abrir `http://localhost:8000/registro/` para el formulario y `http://localhost:8000/rrhh/` para el panel. Los valores de `.env.example` sirven **solo** para desarrollo; sustituir secretos y contraseñas antes de usar el sistema con datos reales.

## Pruebas

```sh
docker compose run --rm web python manage.py test onboarding
docker compose run --rm web python manage.py check
```

Las pruebas usan una base PostgreSQL temporal creada por Django. Se usan mocks para el reloj en los casos de vencimiento de sesión. El Excel exportado se abre y comprueba durante las pruebas. La base local de desarrollo no recibe registros históricos.

## Entrega al equipo de despliegue

- Todas las migraciones de `onboarding/migrations/` son la definición ejecutable del esquema propio; ejecutar `python manage.py migrate --noinput` para aplicarlas completas. `docs/onboarding.sql` es una referencia SQL parcial del esquema inicial, ajustada para retirar Derechohabientes; no representa las ampliaciones posteriores y depende de las tablas `auth_user` creadas por Django. **No ejecutar ese SQL además de `migrate`**.
- `docs/schema.md` describe relaciones, restricciones y reglas de negocio. `docs/fields.md` muestra el tratamiento de cada grupo de columnas del Excel. `onboarding/data/catalogs.json` contiene únicamente opciones y ubicaciones, sin registros personales históricos.
- Construir la imagen con el `Dockerfile`, configurar variables según `.env.example`, ejecutar `migrate` y `seed_catalogs`, crear cuentas RR. HH. con `create_hr_user`, y exponer la aplicación por HTTPS a través del proxy del servidor.
- En producción: `DJANGO_DEBUG=0`, secreto y contraseña PostgreSQL aleatorios, `DJANGO_ALLOWED_HOSTS` con el dominio, `DJANGO_CSRF_TRUSTED_ORIGINS` con la URL HTTPS y `DJANGO_SECURE_SSL_REDIRECT=1`. Si el proxy **sobrescribe** `X-Forwarded-Proto` y `X-Forwarded-For`, configurar `DJANGO_TRUST_PROXY=1`; de otro modo dejarlo en `0`.
- Configurar copias periódicas de PostgreSQL y probar una restauración antes de la puesta en producción. Programar `python manage.py cleanup_attempts` diariamente para eliminar registros de limitación de intentos antiguos. Ejecutar `python manage.py check --deploy` con los valores de producción.
- Los archivos estáticos se incorporan a la imagen durante `collectstatic` y se sirven con WhiteNoise. El contenedor `web` escucha en el puerto 8000; `compose.yaml` lo vincula solo a `127.0.0.1` para usar un proxy HTTPS delante.
- `scripts/backup_db.sh` y `scripts/restore_db.sh` permiten generar un respaldo y restaurarlo en una base nueva. Las instrucciones, responsabilidades del equipo de producción y resultados de validación están en [`docs/production-handoff.md`](docs/production-handoff.md). No hay programación automática de respaldos ni un nuevo servicio de monitoreo.

## Operación

- Las sesiones de RR. HH. terminan tras 12 horas desde el ingreso o 30 minutos sin actividad. Las contraseñas se guardan como hash Argon2; no se vencen ni se almacenan en texto claro.
- Para cambiar una contraseña: `docker compose run --rm -it web python manage.py changepassword NOMBRE_USUARIO`.
- El formulario público solicita únicamente régimen pensionario en la sección Pensión; no solicita plan de salud, EsSalud +Vida, CUSPP, comisión AFP ni cuenta CTS. La aprobación exige CUSPP y comisión si el régimen contiene `AFP`; RR. HH. puede completarlos al editar. La cuenta de sueldo, incluido CCI, es obligatoria para el envío. Los estudios son opcionales. Los datos de CTS existentes se conservan para la gestión interna.
- Los números de documento, cuenta y CCI se guardan como texto para conservar ceros iniciales. La edad y el mes de cumpleaños se calculan al consultar o exportar; no se guardan como columnas fijas.
- Tipo y número de documento, teléfono personal y correo personal deben ser únicos entre colaboradores. El teléfono se guarda solo con dígitos y el correo en minúsculas. El formulario público comprueba duplicados al enviarse y muestra un aviso genérico; RR. HH. ve el campo repetido al editar. Si la migración `0004` detecta contactos duplicados en datos existentes, hay que corregirlos antes de aplicarla.
- El Excel descargado incluye las siete hojas descritas al final de este documento, estados y claves internas. No usa fórmulas del archivo de referencia.
- Los cambios de estado se guardan junto con su evento de historial en una sola transacción, con bloqueo del colaborador durante la operación.

## Actualización del formulario con los puntos 4 al 9

El formulario incorpora datos familiares, salud, vivienda y comunidad, economía, relaciones sociales y ocio. No incluye el punto 10, firma, huella ni aceptación. Las reglas completas están en `docs/fields.md`.

Después de construir la nueva imagen y antes de atender registros con ella, ejecutar:

```sh
docker compose build web
docker compose run --rm web python manage.py migrate --noinput
docker compose run --rm web python manage.py seed_catalogs
docker compose up -d web
```

La migración conserva los registros anteriores con `form_version=1` y mantiene sus estados. RR. HH. puede completarlos por sección; las secciones nuevas aún sin responder no bloquean las correcciones de datos previos. El formulario público crea registros versión 2 con todos los nuevos apartados obligatorios según sus reglas. No hay nuevos bloqueos de aprobación.

El Excel incluye, en este orden, `Colaboradores`, `Cuentas`, `Familiares`, `Salud`, `Vivienda y comunidad`, `Economía` y `Relaciones sociales`; esta última incluye ocio. La declaración de registro de familiares se agrega como última columna de `Colaboradores`. Las otras columnas existentes conservan su posición.

## Retirada de Derechohabientes

Por decisión explícita de alcance, Derechohabientes se elimina del formulario público, la consulta y edición de RR. HH., el Excel y la base de datos. Los demás campos y Datos familiares se conservan; no se agregan campos faltantes del documento de referencia.

La migración `0005_remove_dependents` elimina definitivamente la tabla y sus registros, la clave `dependents` de los eventos de historial, los catálogos exclusivos `relationship` y `supporting_document` y los permisos del modelo retirado. Conserva los demás cambios y los datos de cada evento, aunque quede sin cambios al quitar su única clave. Los catálogos compartidos y `family_relationship` se mantienen. `seed_catalogs` ya no vuelve a cargar los catálogos retirados. Las peticiones antiguas con campos `dep-*` se ignoran sin bloquear un envío válido.

Detener la versión anterior antes de aplicar la migración, pues utiliza la tabla retirada:

```sh
docker compose build web
docker compose stop web
docker compose run --rm --no-deps web python manage.py migrate --noinput
docker compose run --rm --no-deps web python manage.py seed_catalogs
docker compose up -d web
```

Revertir la migración puede recrear la tabla vacía; no recupera los datos, catálogos, permisos ni cambios borrados. Una recuperación de datos requiere un respaldo anterior. Los respaldos y Excel descargados anteriormente son archivos externos a esta migración y conservan su política de custodia.
