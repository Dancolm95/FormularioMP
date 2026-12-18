# Formulario de alta de colaboradores

Aplicación Django para registrar nuevos colaboradores desde un ordenador. Los formularios públicos de Planilla y Temporal solo crean solicitudes. RR. HH. revisa, corrige, observa o aprueba desde `/rrhh/` y descarga Excel separados por tipo, con todos los estados.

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
openssl rand -hex 12  # ATTACHMENTS_ACCESS_KEY_ID
openssl rand -hex 32  # ATTACHMENTS_SECRET_ACCESS_KEY
```

Asigne los dos valores generados en `.env`. Si ya tiene un `.env`, añada las variables nuevas de `.env.example` y conserve sus valores existentes.

```sh
docker compose build
docker compose up -d db
docker compose run --rm --no-deps web python manage.py migrate --noinput
docker compose run --rm --no-deps web python manage.py seed_catalogs
docker compose run --rm --no-deps -it web python manage.py create_hr_user rrhh
docker compose up -d web
```

Abrir `http://localhost:8000/registro/` para Planilla, `http://localhost:8000/registro/temporal/` para Temporal y `http://localhost:8000/rrhh/` para el panel compartido. Los valores de `.env.example` sirven **solo** para desarrollo; sustituir secretos y contraseñas antes de usar el sistema con datos reales.

## Pruebas

### Datos para demostración

Después de aplicar las migraciones y cargar `seed_catalogs`, se pueden añadir dos
colaboradores ficticios a la base local:

```sh
docker compose run --rm web python manage.py seed_demo
```

Si la imagen se construyó antes de añadir este comando, ejecutar primero
`docker compose build web`.

- **Ana María Pérez Rojas**, DNI `00000001`: Planilla (personal fijo), con cuenta
  de sueldo, estudios, pensión AFP completa, un familiar y las secciones adicionales.
- **Carlos Andrés García Flores**, DNI `00000002`: Temporal, con cuenta de sueldo,
  tallas de uniforme, contacto de emergencia y domicilio.

Ambos quedan pendientes de revisión y se ven en `http://localhost:8000/rrhh/`,
con una nota que los identifica como DEMO. Los correos usan `example.test` y todos
los datos, incluidas las cuentas bancarias, son ficticios. No se crean cuentas de
acceso; se utiliza el usuario RR. HH. existente. El comando valida con los mismos
formularios de la aplicación y guarda todo en una transacción. Se puede repetir
sin duplicar registros ni sobrescribir las ediciones de RR. HH.; si un documento,
teléfono o correo ya pertenece a otro registro, se cancela la carga completa.

### Ejecutar las pruebas

```sh
docker compose up -d --wait db
docker compose run --rm --no-deps web python manage.py test onboarding
docker compose run --rm --no-deps web python manage.py check
```

Las pruebas usan una base PostgreSQL temporal creada por Django. Se usan mocks para el reloj en los casos de vencimiento de sesión y para S3 y el escáner en las pruebas de las rutas públicas. El Excel exportado se abre y comprueba durante las pruebas. La base local de desarrollo no recibe registros históricos.

## Documentos adjuntos

Planilla y Temporal solicitan documento de identidad, CV y una foto del colaborador. El frente y el reverso del DNI o Carnet de Extranjería se adjuntan en archivos separados. El CUL es opcional. Planilla admite además el DNI del cónyuge y un archivo por hijo, hasta diez. Cada archivo puede pesar hasta 5 MiB y cada solicitud admite hasta 50 MiB de adjuntos. Identidad admite PDF, JPEG y PNG. La foto se presenta en JPEG o PNG y el CV y el CUL en PDF.

Django valida el formato real y consulta a ClamAV antes de guardar cada objeto en SeaweedFS. RR. HH. ve la foto y descarga los adjuntos desde la ficha. Durante el primer arranque, espere a que el escáner tenga sus firmas cargadas. El formulario conserva los datos y archivos seleccionados durante los reintentos en la página abierta. [Configuración y recuperación de adjuntos](docs/production-handoff.md#almacenamiento-de-adjuntos).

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
- El formulario público de Planilla solicita únicamente régimen pensionario en la sección Pensión; no solicita plan de salud, EsSalud +Vida, CUSPP, comisión AFP ni cuenta CTS. La aprobación exige CUSPP y comisión si el régimen contiene `AFP`; RR. HH. puede completarlos al editar. La cuenta de sueldo, incluido CCI, es obligatoria para el envío. Los estudios son opcionales. Los datos de CTS existentes se conservan para la gestión interna.
- Los números de documento, cuenta y CCI se guardan como texto para conservar ceros iniciales. La edad y el mes de cumpleaños se calculan al consultar o exportar; no se guardan como columnas fijas.
- Tipo y número de documento, teléfono personal y correo personal deben ser únicos entre colaboradores. El teléfono se guarda solo con dígitos y el correo en minúsculas. El formulario muestra un aviso junto a cada campo repetido. Si la migración `0004` detecta contactos duplicados en datos existentes, hay que corregirlos antes de aplicarla.
- El Excel de Planilla incluye las siete hojas descritas al final de este documento, estados y claves internas. No usa fórmulas del archivo de referencia.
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

La migración conserva los registros anteriores con `form_version=1` y mantiene sus estados. RR. HH. puede completarlos por sección; las secciones nuevas aún sin responder no bloquean las correcciones de datos previos. El formulario público de Planilla crea registros versión 2 con todos los nuevos apartados obligatorios según sus reglas. No hay nuevos bloqueos de aprobación.

El Excel incluye, en este orden, `Colaboradores`, `Cuentas`, `Familiares`, `Salud`, `Vivienda y comunidad`, `Economía` y `Relaciones sociales`; esta última incluye ocio. La declaración de registro de familiares se agrega como última columna de `Colaboradores`. Las otras columnas existentes conservan su posición.

## Funcionalidades futuras
- Limitar los permisos por usuarios para que solo un rol pueda descargar el excel.
- Agregar verificación por segundo factor.
- Agregar invitacione individuales para el llenado del formulario.

## Planilla y Temporal

El tipo se guarda en `Employee.registration_type`: `planilla` se muestra como **Planilla** y `temporal` como **Temporal**. La migración `0006_employee_registration_type` asigna Planilla a todos los registros existentes sin cambiar respuestas, estados ni `form_version`, y permite discapacidad sin respuesta para Temporal. El formulario de Planilla sigue exigiendo discapacidad.

- `/registro/`: formulario de Planilla, con sus reglas y secciones actuales.
- `/registro/temporal/`: 29 campos en cinco secciones: datos personales (11), datos de pago para sueldo (5), tallas de uniforme (5), contacto de emergencia (3) y dirección (5). Apellido materno y referencia conservan sus excepciones de obligatoriedad.
- El servidor fija el tipo según la ruta y lo conserva al editar. Temporal ignora campos adicionales de Planilla, CTS y familiares; no inventa respuestas de salud. No hay conversión entre tipos.
- `/rrhh/`: listado compartido con etiquetas Planilla/Temporal; la ficha y edición temporal muestran sus datos de registro, además de estado, notas e historial. Los temporales anteriores pueden conservar las tallas pendientes; si se completa el bloque, se requieren las cinco tallas. Los estados y sus transacciones de auditoría se conservan. Temporal exige cuenta de sueldo y Planilla conserva las condiciones de AFP.
- El panel de RR. HH. permite combinar filtros de estado y tipo con la búsqueda por nombre o documento. Con JavaScript, la tabla se actualiza mientras se escribe y la selección para descarga se borra al cambiar los resultados.
- En ambos formularios, el Carnet de Extranjería requiere exactamente 8 o 9 dígitos. La regla se valida en el navegador y en el servidor.
- Documento, teléfono personal y correo siguen siendo únicos entre ambos tipos: una persona no puede volver a registrarse por el otro enlace.
- **Descargar Planilla**, `/rrhh/exportar/`: siete hojas, únicamente registros Planilla, archivo `altas_colaboradores.xlsx`.
- **Descargar Temporal**, `/rrhh/exportar/temporales/`: hojas `Colaboradores` y `Cuentas`, únicamente registros Temporal, archivo `altas_temporales.xlsx`. Colaboradores conserva los campos capturados y los metadatos de ID, estado, fechas y nota de RR. HH.; Cuentas conserva sus columnas y las cuentas de sueldo.

Las descargas usan POST e incluyen solo las filas marcadas de cada tipo, en cualquier estado. La selección se limita a la página actual (hasta 200 filas) y se borra al navegar o aplicar filtros. Ambas descargas requieren acceso de RR. HH. Se conservan ceros iniciales y protección de fórmulas. Para actualizar, construir la nueva imagen, ejecutar todas las migraciones antes de iniciarla y mantener los catálogos mediante `seed_catalogs`. La separación de tipos se controla mediante listas explícitas y el flujo compartido; no requiere servicios ni dependencias adicionales.
