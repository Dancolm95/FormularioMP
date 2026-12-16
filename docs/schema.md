# Esquema PostgreSQL

La fuente de verdad son las migraciones de `onboarding/migrations/`. `onboarding.sql` conserva una referencia parcial del DDL inicial, ajustada para excluir el modelo retirado; no es una instalación alternativa ni el esquema completo actual. Las tablas estándar `auth_user`, `django_session`, `django_migrations` y permisos se crean con `python manage.py migrate`.

## Relaciones

```mermaid
erDiagram
    EMPLOYEE ||--|{ PAYMENT_ACCOUNT : tiene
    EMPLOYEE ||--o{ FAMILY_MEMBER : registra
    EMPLOYEE ||--o{ APPLICANT_ATTACHMENT : adjunta
    EMPLOYEE ||--o{ REVIEW_EVENT : historial
    AUTH_USER ||--o{ REVIEW_EVENT : realiza
```

| Tabla | Clave | Datos principales y reglas |
| --- | --- | --- |
| `onboarding_employee` | `id UUID` | Tipo `registration_type` (`planilla`/`temporal`), identidad, contacto, estudios, salud/pensión, domicilio, tallas y emergencia; `status` (`pendiente`, `observado`, `aprobado`), notas y fechas. Únicos `(document_type, document_number)`, `phone` y `email` sin distinguir mayúsculas. |
| `onboarding_paymentaccount` | `id UUID` | `employee_id` FK, `kind` (`SALARIO`, `CTS`), banco, tipo/número de cuenta, CCI, moneda y activo. Único `(employee_id, kind)`. Número de cuenta y CCI son texto. |
| `onboarding_familymember` | `id UUID` | `employee_id` FK, parentesco, nombre, ocupación, nacimiento, convivencia y dependencia económica. La edad se calcula. |
| `onboarding_applicantattachment` | `id UUID` | `employee_id` FK protegida ante el borrado del colaborador, categoría, clave única del objeto en S3, nombre original, MIME detectado, tamaño en bytes y fecha. Cada categoría admite un archivo por colaborador, salvo los DNI de hijos. |
| `onboarding_reviewevent` | `id bigint` | `employee_id` FK, `actor_id` FK nullable a `auth_user`, acción, cambios JSONB y fecha. Un evento público no tiene actor. |
| `onboarding_catalogoption` | `id bigint` | Categoría, etiqueta, orden y activo. Único `(category, label)`. |
| `onboarding_location` | `id bigint` | Departamento, provincia y distrito. Único por la terna. |
| `onboarding_ratelimitattempt` | `id bigint` | Hash de clave de intento y fecha; no almacena IP en texto. Se limpia diariamente. |

La clave ajena de cuentas, familiares e historial usa `ON DELETE CASCADE` para el colaborador en Django. El formulario crea colaborador, cuenta de sueldo y familiares en una sola transacción. La regla de **al menos una cuenta de sueldo** y la validación de campos requeridos se aplican en la aplicación; las restricciones únicas también se aplican en PostgreSQL.

La migración `0004_unique_employee_contacts.py` normaliza teléfono personal a dígitos y correo personal a minúsculas antes de crear los índices únicos. Si encuentra valores repetidos, se detiene para que RR. HH. corrija los registros existentes. El teléfono de emergencia no es único porque varias personas pueden compartirlo.

## Estados y datos derivados

- `pendiente`: envío recibido o devuelto a revisión. `observado`: requiere nota. `aprobado`: RR. HH. validó el registro.
- La aprobación de un registro Planilla afiliado AFP requiere `cuspp` y `pension_commission`. La edición de un registro aprobado no puede eliminar esos datos mientras conserve AFP.
- Nombre completo, edad y mes de cumpleaños se derivan de nombres y nacimiento. La edad se recalcula con la fecha actual de Lima.
- El historial registra cambios y estados. Solo usuarios RR. HH. autenticados acceden a los datos y a la exportación.

## Ampliación del formulario versión 2

La migración `0002_employee_allergies_detail_employee_blood_group_and_more.py` agrega los apartados 4–9 sin modificar `0001_initial.py`. El SQL de referencia `onboarding.sql` es parcial; la fuente ejecutable del esquema completo son las migraciones Django.

- `Employee.form_version` conserva 1 para registros anteriores; la vista pública asigna 2 en nuevos ingresos. No se inventan respuestas ni se cambian estados durante la migración.
- `Employee` agrega los datos individuales familiares, de salud, vivienda, economía, relaciones sociales y ocio. Los Sí/No nuevos son booleanos anulables, las selecciones múltiples son JSON con listas, las medidas y porcentajes son decimales de dos posiciones y los textos admiten vacío para compatibilidad.
- `onboarding_familymember`: UUID, FK `employee_id` con borrado en cascada, parentesco, detalle, nombre completo, ocupación, nacimiento opcional, convivencia y dependencia económica. La edad se calcula, no se almacena.
- La aplicación valida secciones y campos condicionales. Una sección anterior sin datos puede quedar pendiente; una sección iniciada debe cumplir sus reglas. La alta y la edición guardan colaborador, cuentas y familiares dentro de una transacción.
- El historial incluye todos los campos individuales y las altas, modificaciones y bajas de familiares. Se mantienen permisos y criterios de aprobación existentes.

## Retirada de Derechohabientes

La migración `0005_remove_dependents.py` elimina `onboarding_dependent` y sus registros. Limpia únicamente la clave `dependents` de los JSON del historial y conserva el resto del evento. También elimina los catálogos exclusivos `relationship` y `supporting_document` y el tipo de contenido del modelo con sus permisos. No modifica colaboradores, cuentas ni familiares. Las migraciones anteriores permanecen intactas; una reversión de esquema no recupera los datos borrados.

## Tipos de registro

La migración `0006_employee_registration_type.py` agrega `Employee.registration_type` con los valores `planilla` y `temporal` y valor inicial `planilla`, preservando los registros anteriores y `form_version`. También permite `Employee.disability = NULL`, para representar que Temporal no pregunta este dato; el formulario Planilla conserva su respuesta obligatoria.

Ambos tipos comparten las tablas de colaboradores, cuentas, adjuntos e historial y sus restricciones únicas. El alta temporal guarda colaborador, cuenta de sueldo, referencias a adjuntos e historial en una transacción de PostgreSQL. Los archivos se guardan primero en un bucket privado. El tipo es fijo para el registro público y la edición de RR. HH. La aprobación temporal exige cuenta de sueldo. El panel distingue ambos tipos y las exportaciones los separan en archivos de siete y dos hojas respectivamente.
