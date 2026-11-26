# Esquema PostgreSQL

La fuente de verdad es la migración `onboarding/migrations/0001_initial.py`. `onboarding.sql` muestra el DDL PostgreSQL generado por `sqlmigrate`. Las tablas estándar `auth_user`, `django_session`, `django_migrations` y permisos se crean con `python manage.py migrate`.

## Relaciones

```mermaid
erDiagram
    EMPLOYEE ||--|{ PAYMENT_ACCOUNT : tiene
    EMPLOYEE ||--o{ DEPENDENT : registra
    EMPLOYEE ||--o{ REVIEW_EVENT : historial
    AUTH_USER ||--o{ REVIEW_EVENT : realiza
```

| Tabla | Clave | Datos principales y reglas |
| --- | --- | --- |
| `onboarding_employee` | `id UUID` | Identidad, contacto, estudios, salud/pensión, domicilio, tallas y emergencia; `status` (`pendiente`, `observado`, `aprobado`), notas y fechas. Único `(document_type, document_number)`. |
| `onboarding_paymentaccount` | `id UUID` | `employee_id` FK, `kind` (`SALARIO`, `CTS`), banco, tipo/número de cuenta, CCI, moneda y activo. Único `(employee_id, kind)`. Número de cuenta y CCI son texto. |
| `onboarding_dependent` | `id UUID` | `employee_id` FK, identidad, vínculo, tipo de sustento, salud y domicilio. Único `(employee_id, document_type, document_number)`. |
| `onboarding_reviewevent` | `id bigint` | `employee_id` FK, `actor_id` FK nullable a `auth_user`, acción, cambios JSONB y fecha. Un evento público no tiene actor. |
| `onboarding_catalogoption` | `id bigint` | Categoría, etiqueta, orden y activo. Único `(category, label)`. |
| `onboarding_location` | `id bigint` | Departamento, provincia y distrito. Único por la terna. |
| `onboarding_ratelimitattempt` | `id bigint` | Hash de clave de intento y fecha; no almacena IP en texto. Se limpia diariamente. |

La clave ajena de cuentas, derechohabientes e historial usa `ON DELETE CASCADE` para el colaborador en Django. El formulario crea colaborador, cuenta de sueldo y derechohabientes en una sola transacción. La regla de **al menos una cuenta de sueldo** y la validación de campos requeridos se aplican en la aplicación; las restricciones únicas también se aplican en PostgreSQL.

## Estados y datos derivados

- `pendiente`: envío recibido o devuelto a revisión. `observado`: requiere nota. `aprobado`: RR. HH. validó el registro.
- La aprobación de un afiliado AFP requiere `cuspp` y `pension_commission`. La edición de un registro aprobado no puede eliminar esos datos mientras conserve AFP.
- Nombre completo, edad y mes de cumpleaños se derivan de nombres y nacimiento. La edad se recalcula con la fecha actual de Lima.
- El historial registra cambios y estados. Solo usuarios RR. HH. autenticados acceden a los datos y a la exportación.
