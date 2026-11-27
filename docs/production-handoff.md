# Entrega del MVP a producción

Estado: MVP funcional verificado localmente. La habilitación con datos reales requiere configuración del servidor y aceptación de RR. HH. en el entorno destino.

## Cambios incluidos

- Cambio de estado y evento de auditoría en una transacción con bloqueo del colaborador. Un fallo al crear el evento revierte también estado, nota y fechas. Los cambios de estado simultáneos sobre un colaborador se serializan.
- Retirada de Derechohabientes del registro, RR. HH., Excel y base de datos mediante `0005_remove_dependents`. Se borran sus registros, catálogos exclusivos, permisos y su clave de cambios del historial. Los demás campos y Datos familiares se conservan.
- Herramientas de respaldo y restauración manual con Docker Compose.
- Se conservan los logs existentes; no se agregó monitoreo ni integración externa.

## Respaldar PostgreSQL

Requisitos: Bash, Docker Compose, servicio `db` iniciado y un directorio de destino existente y protegido. Los scripts usan PostgreSQL dentro de `db`, con sus variables `POSTGRES_USER`, `POSTGRES_PASSWORD` y `POSTGRES_DB`. No pasar contraseñas como argumentos ni incorporarlas a los scripts.

Desde la raíz del proyecto, con una ruta y nombre nuevos:

```bash
./scripts/backup_db.sh /ruta/protegida/formulario-2026-11-27.dump
```

El archivo se genera en formato personalizado de `pg_dump`, con permisos `0600`. Se escribe primero en un temporal en el mismo directorio y se publica al completarse; un destino existente se rechaza. Un fallo o interrupción normal elimina el temporal y no publica el archivo final. Un apagado abrupto puede dejar un `.partial.*`, que no debe tratarse como respaldo válido. El directorio también debe restringir el acceso. El archivo contiene datos personales y credenciales en forma de hash: protegerlo como la propia base de datos.

El respaldo contiene una base y sus migraciones; no incluye roles globales de PostgreSQL, secretos de despliegue ni configuración del servidor. Estos elementos deben administrarse por separado. No se aplica retención ni borrado automático.

Los patrones de respaldos y temporales están excluidos de Git y de la construcción Docker. Guardar los respaldos fuera del repositorio; esas exclusiones no sustituyen los permisos ni el almacenamiento protegido.

## Restaurar en una base nueva

Usar PostgreSQL 16 para la prueba de recuperación de esta entrega y un usuario con permiso para crear bases:

```bash
./scripts/restore_db.sh /ruta/protegida/formulario-2026-11-27.dump restore_validacion
```

El nombre debe comenzar por `restore_`, continuar únicamente con letras minúsculas, números o `_`, y tener un máximo de 63 caracteres. La base debe ser nueva: se rechazan bases existentes y la base configurada para la aplicación. El script no ejecuta `DROP DATABASE`, `--clean` ni reemplaza datos.

El archivo se inspecciona antes de crear la base. La restauración usa una sola transacción, se detiene ante errores y omite propietarios y privilegios originales; los objetos quedan bajo el usuario utilizado. Restaurar únicamente archivos de procedencia confiable. Si la restauración falla después de crear la base, esta puede quedar vacía y se conserva para inspección; no se borra automáticamente.

Restaurar no cambia la conexión de la aplicación. Antes de un cambio de servicio, el equipo debe validar registros, relaciones, historial, migraciones y permisos de la base recuperada. Para un cambio de versión de la aplicación, aplicar todas las migraciones pendientes sobre la copia recuperada después de verificar la restauración original. El cambio de conexión y el retorno a la base anterior se coordinan por separado.

Para seleccionar otro proyecto Compose, usar sus variables estándar con rutas absolutas. Por ejemplo:

```bash
COMPOSE_FILE=/ruta/compose.yaml COMPOSE_PROJECT_NAME=formulario \
  ./scripts/backup_db.sh /ruta/protegida/nuevo-respaldo.dump
COMPOSE_FILE=/ruta/compose.yaml COMPOSE_PROJECT_NAME=formulario \
  ./scripts/restore_db.sh /ruta/protegida/nuevo-respaldo.dump restore_validacion
```

Los scripts se posicionan en la raíz del repositorio. No publican credenciales en su salida; no ejecutarlos con trazado de shell (`bash -x`).

## Responsabilidades pendientes del equipo receptor

1. Configurar secretos, dominio, HTTPS y proxy; desactivar `DEBUG` y ejecutar `python manage.py check --deploy` con la configuración definitiva.
2. Preparar la base, ejecutar **todas** las migraciones y `seed_catalogs`, crear cuentas nominales de RR. HH. y comprobar los estáticos.
3. Elegir destino de respaldo protegido y fuera del servidor, frecuencia, retención, cifrado según su infraestructura y responsable de comprobar fallos. Programar los respaldos y probar una restauración en el entorno destino. Los scripts entregados no constituyen un servicio de respaldo automático.
4. Programar `cleanup_attempts` diariamente y definir reinicio de servicios y operación de los logs existentes.
5. Repetir el flujo con datos ficticios a través del dominio HTTPS definitivo y obtener la aceptación de RR. HH., incluyendo revisión del Excel.

La evidencia local permite entregar el MVP para despliegue; no sustituye estos pasos antes de utilizar datos reales.


### Actualización de la aplicación local

Se aplicó `0005_remove_dependents` y se ejecutó `seed_catalogs` en la base local existente, deteniendo previamente la versión anterior. La aplicación se reconstruyó e inició en el puerto `8000`; el navegador confirmó ausencia de la sección y de campos `dep-*`, con Datos familiares disponible. La base tenía un colaborador y cero derechohabientes antes de la actualización.

La comparación de totales y huellas SHA-256 antes y después confirmó igualdad de colaboradores, cuentas, familiares, resto del historial, catálogos compartidos, ubicaciones e intentos registrados. Se comprobó además la ausencia de la tabla retirada, de sus dos categorías exclusivas y de la clave `dependents` en el historial. No se ingresaron los datos ficticios del navegador en esta base.

Al terminar se retiraron los contenedores, la red y el volumen del proyecto aislado de pruebas. La aplicación local principal quedó iniciada con la versión corregida. La captura de la revisión con datos ficticios se conserva fuera del repositorio.

## Entrega de Planilla y Temporal

Esta ampliación añade `/registro/temporal/` con 24 campos y conserva `/registro/` para Planilla. RR. HH. comparte el panel y distingue las etiquetas **Planilla** y **Temporal**. El tipo se fija por la ruta, permanece al editar y no sustituye `form_version`. Los duplicados siguen siendo globales. Las secciones de Planilla mantienen sus reglas; Temporal solo exige sus cuatro secciones y cuenta de sueldo.

Antes de iniciar la nueva imagen, aplicar todas las migraciones, incluida `0006_employee_registration_type`. Los registros anteriores quedan como Planilla sin cambios en respuestas o estados. Discapacidad admite `NULL` para los temporales que no responden esa pregunta; Planilla conserva su validación obligatoria.

Las dos descargas requieren acceso de RR. HH. y contienen todos los estados de su tipo: **Descargar Planilla** conserva siete hojas y `altas_colaboradores.xlsx`; **Descargar Temporal**, `/rrhh/exportar/temporales/`, genera `altas_temporales.xlsx` con `Colaboradores` y `Cuentas`. El archivo temporal omite columnas ajenas a su formulario.

Validación del 27 de noviembre de 2026 en el proyecto Docker aislado `formulariomp-temporal`, PostgreSQL 16, una base y un volumen propios, y puerto `18080`. Solo se utilizaron datos ficticios; la evidencia anterior conserva su contexto de versión.

| Comprobación | Resultado |
| --- | --- |
| Suite Django | 58 pruebas aprobadas: regresión de Planilla, 24 campos de Temporal, campos adicionales ignorados, tipo fijo, duplicados entre tipos, edición/aprobación con historial y exportaciones separadas |
| Migración de datos anteriores | Todos quedan como Planilla; respuestas, discapacidad, estados y `form_version` conservados |
| Configuración y esquema | `check` sin incidencias; `makemigrations --check --dry-run` sin cambios |
| Imagen Docker | Construcción y `collectstatic` correctos |
| Navegador: Temporal | Exactamente 24 campos y cuatro secciones; ubicaciones encadenadas y envío recibido |
| Navegador: Planilla | Apartados actuales presentes y envío completo recibido |
| Navegador: RR. HH. | Columna Tipo con Planilla/Temporal, dos controles de descarga, ficha y edición temporal de 24 campos; dirección editada y aprobación con historial correctas |
| Excel sobre los registros del navegador | Respuestas de ambas rutas verificadas con el cliente Django autenticado y abiertas con `openpyxl`: siete/dos hojas, un colaborador y una cuenta por tipo, relaciones y ceros iniciales correctos; dirección editada y estado aprobado conservados en Temporal |

La automatización de descargas del navegador se interrumpió en la herramienta y no produjo un archivo verificable. Los controles y sus enlaces se comprobaron en pantalla; los archivos se verificaron mediante las mismas rutas del servidor sobre los datos ficticios creados desde el navegador. No se presenta esa comprobación como una descarga de navegador completada.

### Actualización local de Planilla y Temporal

Se aplicó `0006_employee_registration_type` en la base local existente y se inició la nueva imagen. Antes y después se compararon totales y huellas SHA-256 de todas las tablas propias, excluyendo únicamente la nueva columna: datos, respuestas, cuentas, historial, catálogos, ubicaciones e intentos permanecieron iguales. El colaborador existente quedó como Planilla. No se introdujeron registros ficticios en esta base.

Las dos rutas públicas del puerto `8000` respondieron HTTP 200. Planilla conservó sus apartados y Temporal mostró exactamente 24 campos. Se retiraron los contenedores, la red y el volumen del entorno de validación; la aplicación local principal quedó iniciada. La captura del panel con los dos tipos y las descargas se conserva fuera del repositorio.
