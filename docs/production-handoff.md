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

## Evidencia anterior sustituida — 27 de noviembre de 2026

Esta evidencia corresponde a la versión anterior con Derechohabientes. Se conserva como antecedente de las pruebas de respaldo; no certifica la versión corregida ni autoriza entregar aquel alcance.

Se utilizó un proyecto Docker separado, una base PostgreSQL nueva, un volumen propio y el puerto local `18080`. No se restauró ni se ingresaron datos de prueba en la base de desarrollo. El usuario temporal y todos los datos utilizados fueron ficticios.

| Comprobación | Resultado |
| --- | --- |
| Imagen Docker | Construcción correcta, incluidos archivos estáticos |
| Suite Django | 48 pruebas aprobadas, incluidas reversión de observación/aprobación si falla auditoría, bloqueo con dos conexiones PostgreSQL, edición auditada de derechohabientes y conservación de su selección de discapacidad |
| Esquema | `makemigrations --check --dry-run`: sin cambios |
| Navegador: formulario incompleto | Errores visibles y posibilidad de corregir el envío |
| Navegador: ubicaciones y formularios dinámicos | Departamento/provincia/distrito y alta de familiar/derechohabiente correctos |
| Navegador: envío completo | Registro recibido con cuenta de sueldo, familiar y derechohabiente |
| Navegador: RR. HH. | Acceso protegido, ingreso, observación, edición, aprobación e historial visibles; cierre de sesión correcto |
| Excel descargado desde navegador | Ocho hojas; IDs relacionados, estado aprobado, cuenta con ceros iniciales y cambios de domicilio/salud/discapacidad comprobados con `openpyxl` |
| Respaldo/restauración | Archivo personalizado con permisos `0600`; copia recuperada con igualdad de 2.387 registros serializados y 22 migraciones aplicadas |
| Controles de scripts | Rechazo de archivo de salida existente, base de destino existente, nombre de base no permitido y archivo inválido; respaldo fallido sin archivo final ni temporales residuales |

Los registros comparados incluyen catálogos, autenticación e historial; no representan 2.387 colaboradores. La prueba tuvo un colaborador, una cuenta, un derechohabiente y un familiar. No fue una prueba de carga ni una certificación de HTTPS o infraestructura de producción.

Al terminar se retiraron los contenedores, la red, el volumen, los respaldos y el Excel temporal de la validación. Los servicios originales de desarrollo permanecieron activos y no se reiniciaron con la nueva imagen. La captura de evidencia se conservó fuera del repositorio.

## Responsabilidades pendientes del equipo receptor

1. Configurar secretos, dominio, HTTPS y proxy; desactivar `DEBUG` y ejecutar `python manage.py check --deploy` con la configuración definitiva.
2. Preparar la base, ejecutar **todas** las migraciones y `seed_catalogs`, crear cuentas nominales de RR. HH. y comprobar los estáticos.
3. Elegir destino de respaldo protegido y fuera del servidor, frecuencia, retención, cifrado según su infraestructura y responsable de comprobar fallos. Programar los respaldos y probar una restauración en el entorno destino. Los scripts entregados no constituyen un servicio de respaldo automático.
4. Programar `cleanup_attempts` diariamente y definir reinicio de servicios y operación de los logs existentes.
5. Repetir el flujo con datos ficticios a través del dominio HTTPS definitivo y obtener la aceptación de RR. HH., incluyendo revisión del Excel.

La evidencia local permite entregar el MVP para despliegue; no sustituye estos pasos antes de utilizar datos reales.

## Validación de la retirada de Derechohabientes

La evidencia de este apartado sustituye a la validación funcional anterior. La entrega exige verificar la migración sobre registros anteriores, la ausencia de Derechohabientes en las pantallas y la exportación de siete hojas conservando Datos familiares. El formulario admite peticiones antiguas con campos `dep-*` sin procesarlos ni guardarlos.

Validación ejecutada el 27 de noviembre de 2026 sobre un proyecto Docker separado (`formulariomp-retirada`), PostgreSQL 16, base y volumen propios, y puerto local `18080`. Se utilizaron únicamente datos ficticios.

| Comprobación | Resultado |
| --- | --- |
| Suite Django sobre PostgreSQL | 49 pruebas aprobadas, incluidas retirada de pantallas, peticiones antiguas ignoradas, familiares, Excel, migración con datos anteriores y bloqueo/auditoría de estados |
| Migración con registros anteriores | Tabla y datos de derechohabientes eliminados; resto de cambios, actores y fechas del historial conservados; cuentas, familiares y datos AFP intactos; catálogos exclusivos y permisos retirados |
| Esquema | `makemigrations --check --dry-run`: sin cambios |
| Configuración Django | `check`: sin incidencias |
| Configuración de despliegue aislada | `check --deploy`: sin errores; aviso `security.W021` por HSTS preload, cuya habilitación corresponde al equipo de infraestructura |
| Imagen Docker | Construcción y `collectstatic` correctos |
| Navegador: registro | Envío recibido con cuenta de sueldo y familiar; ubicaciones encadenadas y alta/quita de filas familiares correctas |
| Navegador: RR. HH. | Acceso protegido, ingreso y edición de familiar guardada; ficha y edición sin Derechohabientes |
| Excel descargado desde navegador | Siete hojas en el orden previsto, una fila por hoja con el registro ficticio, ceros iniciales y relaciones conservados |

La aceptación verifica el alcance acordado: se retira exclusivamente Derechohabientes y se mantienen los demás campos. La revisión del navegador y del Excel complementa la suite; no certifica la infraestructura de producción.

Antes de actualizar una instalación existente, construir la imagen y detener `web`; aplicar todas las migraciones y `seed_catalogs`, y después iniciar la nueva versión. La aplicación anterior no puede seguir atendiendo peticiones tras eliminar su tabla. La reversión de esquema no restaura los datos borrados; la recuperación de datos requiere un respaldo anterior. Los respaldos y exportaciones anteriores se administran por separado.

### Actualización de la aplicación local

Se aplicó `0005_remove_dependents` y se ejecutó `seed_catalogs` en la base local existente, deteniendo previamente la versión anterior. La aplicación se reconstruyó e inició en el puerto `8000`; el navegador confirmó ausencia de la sección y de campos `dep-*`, con Datos familiares disponible. La base tenía un colaborador y cero derechohabientes antes de la actualización.

La comparación de totales y huellas SHA-256 antes y después confirmó igualdad de colaboradores, cuentas, familiares, resto del historial, catálogos compartidos, ubicaciones e intentos registrados. Se comprobó además la ausencia de la tabla retirada, de sus dos categorías exclusivas y de la clave `dependents` en el historial. No se ingresaron los datos ficticios del navegador en esta base.

Al terminar se retiraron los contenedores, la red y el volumen del proyecto aislado de pruebas. La aplicación local principal quedó iniciada con la versión corregida. La captura de la revisión con datos ficticios se conserva fuera del repositorio.
