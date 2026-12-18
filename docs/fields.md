# Campos del formulario y origen

El archivo de referencia aporta las hojas `DATOS_PERSONALES`, `DATOS DE PAGO` y `Listas` para los campos vigentes. Los registros históricos no se importan. Esta tabla explica el tratamiento de sus columnas para los nuevos ingresos.

| Origen | Formulario público | Tratamiento |
| --- | --- | --- |
| `DATOS_PERSONALES` A–E, G–I, L–N | Sí | Documento, apellidos aplicables, nombres, sexo, nacionalidad, nacimiento, estado civil, teléfono y correo. Obligatorios salvo apellido materno cuando no corresponda. |
| `DATOS_PERSONALES` F, J–K | No | Nombre completo, edad y mes de cumpleaños calculados al consultar o exportar. |
| `DATOS_PERSONALES` O–Q, T–U | Opcional | Estudios. Si se declara educación técnica o superior, carrera, institución y tipo de centro pasan a ser obligatorios. Año de egreso queda opcional. |
| `DATOS_PERSONALES` R–S | No | Columnas auxiliares de búsqueda del Excel; no se replican. |
| `DATOS_PERSONALES` V–AA | Parcial | El formulario público solicita régimen pensionario y, en Datos de salud, discapacidad. No solicita plan de salud, EsSalud +Vida, CUSPP ni comisión AFP. RR. HH. completa CUSPP y comisión antes de aprobar cuando corresponda AFP. EsSalud +Vida no declarado se guarda sin valor. |
| `DATOS_PERSONALES` AB–AD | Sí | Departamento, provincia, distrito y dirección obligatorios; referencia opcional. |
| `DATOS_PERSONALES` AE–AO | No | GPS, plus code y vacunación excluidos de esta versión. |
| `DATOS_PERSONALES` AP–AW | Sí | Tallas de uniforme y contacto de emergencia. Cada talla exige un valor; se permite `NO APLICA` cuando corresponda. |
| `DATOS DE PAGO` A, E–J | Sí, solo sueldo | Cuenta de sueldo obligatoria. La cuenta CTS no se solicita ni se crea desde el formulario público. Se conservan las cuentas CTS existentes para gestión interna. Documento se relaciona por ID interno. |
| `DATOS DE PAGO` B–D | No | Nombres repetidos mediante fórmula; se obtienen del colaborador. |
| `DATOS DE PAGO` K | RR. HH./sistema | Activo inicia en `Sí`; no se pregunta al colaborador. |

Las opciones se cargan desde `onboarding/data/catalogs.json`, construido a partir de la hoja `Listas`, las validaciones de tallas y los valores de moneda observados. Se corrigió la errata “Universtaria Incompleta” y se excluyeron de la lista de bancos los medios de pago sin cuenta/CCI y las variantes internas de canal o moneda. El catálogo inicial de moneda contiene `Soles`, que es el único valor observado en la hoja de pagos; puede ampliarse en una siguiente versión mediante el catálogo.

## Ampliación FRH 006 puntos 4 al 9

Los apartados se incorporan al registro público, la edición y la ficha de RR. HH. El punto 10 completo queda excluido: no se captura declaración, aceptación, firma ni huella. Los campos de descripción admiten hasta 1.000 caracteres; los nombres, hasta 180. Se elimina el texto compuesto solo por espacios.

| Punto | Captura y reglas | Excel |
| --- | --- | --- |
| 4 Familiares | Declaración Sí/No obligatoria. Si es Sí, al menos un familiar. Parentesco, nombre, convivencia y dependencia económica obligatorios; ocupación y nacimiento opcionales. Otro parentesco exige detalle. Edad calculada con fecha de Lima; no se permiten nacimientos futuros. | `Familiares`: una fila por familiar. La declaración se agrega al final de `Colaboradores`. |
| 5 Salud | Enfermedades, alergias, infecciones actuales, operaciones y tratamiento: Sí/No obligatorio, información condicional y limpieza de detalles al responder No. Enfermedades permite varias opciones y Otras con detalle. Peso, estatura y grupo sanguíneo opcionales; estatura entre 120 y 230 cm y peso entre 40 y 120 kg, ambos con hasta dos decimales. Reutiliza discapacidad y emergencia; detalle de discapacidad opcional. | `Salud`: una fila por colaborador. |
| 6 Vivienda y comunidad | Tipo y zona de selección única. Servicios, materiales y problemas comunitarios de selección múltiple. Todas las preguntas obligatorias. Otro exige detalle; Ninguno, No lo sé y Prefiero no responder son excluyentes. Se reutiliza el domicilio. Se omite Guardería y se usa Vivienda en asentamiento informal. | `Vivienda y comunidad`: una fila por colaborador. |
| 7 Economía | Aportantes múltiples con detalle para Otras personas; negocio propio separado. Porcentajes fijos y variables manuales, obligatorios, entre 0 y 100 y hasta dos decimales. La suma debe ser exactamente 100, validada con Decimal en el servidor. No se piden montos. | `Economía`: una fila por colaborador. |
| 8 Relaciones sociales | Las cuatro preguntas Sí/No son obligatorias, incluida pertenencia política o ideológica. Nombre obligatorio si responde Sí; cargo comunitario opcional. | `Relaciones sociales`: una fila por colaborador. |
| 9 Ocio | Texto obligatorio con ejemplos; se permite indicar Ninguna. | Incluido en `Relaciones sociales`. |

Los catálogos nuevos se definen en `onboarding/supplemental.py` y se cargan en `CatalogOption` mediante `seed_catalogs`. Los familiares usan el catálogo `family_relationship`. El servidor valida todas las opciones y reglas aunque JavaScript esté desactivado.

Las hojas nuevas incluyen ID, tipo/número de documento y nombre del colaborador; los documentos se conservan como texto y los textos que podrían interpretarse como fórmulas se neutralizan. Las listas se exportan como texto legible.

Los registros anteriores conservan sus estados y usan `form_version=1`. Una sección nueva completamente sin responder puede permanecer pendiente; al comenzar a completarla se exigen sus datos obligatorios. Los nuevos registros públicos usan `form_version=2`; Planilla exige todos los apartados correspondientes y Temporal sus cinco secciones. Una respuesta No se guarda distinta de un valor sin completar. Las reglas de aprobación no cambian.

La [matriz de validaciones por campo](validations.md) detalla formatos, límites, obligatoriedad y cobertura de pruebas para registro y edición.

## Decisión de alcance vigente

Derechohabientes queda excluido por indicación expresa del usuario: no se captura, edita, consulta ni exporta. La migración `0005_remove_dependents` elimina sus registros e información estructurada del historial. Se conservan los demás campos existentes, incluidos los procedentes del Excel que no aparecen en FRH 006, por autorización explícita del usuario. No se incorporan los campos faltantes del documento. Datos familiares sigue disponible con sus reglas actuales.

## Formulario Temporal

`registration_type` identifica el tipo de registro: `planilla` (**Planilla**) o `temporal` (**Temporal**). Es un dato del sistema fijado por el enlace de registro, no una pregunta editable. `form_version` conserva su función de versión de los apartados. Todos los registros anteriores quedan como Planilla.

| Sección | Campos capturados | Reglas |
| --- | --- | --- |
| Datos personales (11) | Tipo y número de documento, apellidos paterno/materno, nombres, sexo, nacionalidad, nacimiento, estado civil, teléfono y correo. | Reglas actuales de identidad, edad, nombres, catálogos y contactos. Materno cuando corresponda. |
| Datos de pago (5) | Banco, tipo de cuenta, número de cuenta, CCI y moneda. | Cuenta de sueldo completa; CCI de 20 dígitos; ceros iniciales conservados. |
| Tallas de uniforme (5) | Polo, casaca/chaleco, guantes, pantalón y botas. | Catálogos de Planilla; las cinco son obligatorias y admiten `NO APLICA`. |
| Contacto de emergencia (3) | Nombre completo, parentesco y teléfono. | Obligatorios con las reglas actuales de nombres y teléfono. |
| Dirección (5) | Departamento, provincia, distrito, dirección y referencia. | Ubicación coherente y dirección obligatoria; referencia opcional. |

Temporal no captura estudios, pensión, familiares, salud, vivienda/comunidad, economía, relaciones sociales ni ocio. Los campos ajenos se ignoran incluso si se envían manualmente. Discapacidad queda sin respuesta (`NULL`), las otras preguntas no respondidas conservan su representación vacía; no se convierten en No. No se crean cuentas CTS ni familiares.

La ficha y edición de RR. HH. usan el tipo almacenado y los mismos campos. Los temporales anteriores con el bloque de tallas vacío pueden conservarlo pendiente hasta completarlo con sus cinco valores. Se mantienen duplicados globales por documento, teléfono y correo y los estados de revisión. No se convierte un tipo en otro. Las reglas de Planilla permanecen vigentes.

El Excel Planilla conserva sus siete hojas, columnas y orden. El Excel Temporal incluye solo `Colaboradores` y `Cuentas`; Colaboradores contiene los campos capturados, ID, estado, fechas y nota de RR. HH. en el orden de las columnas existentes. Las descargas se separan por tipo e incluyen todos sus estados.
