# Campos del formulario y origen

El archivo de referencia tiene hojas `DATOS_PERSONALES`, `DATOS DE PAGO`, `DERECHOHABIENTES` y `Listas`. Los registros históricos no se importan. Esta tabla explica el tratamiento de sus columnas para los nuevos ingresos.

| Origen | Formulario público | Tratamiento |
| --- | --- | --- |
| `DATOS_PERSONALES` A–E, G–I, L–N | Sí | Documento, apellidos aplicables, nombres, sexo, nacionalidad, nacimiento, estado civil, teléfono y correo. Obligatorios salvo apellido materno cuando no corresponda. |
| `DATOS_PERSONALES` F, J–K | No | Nombre completo, edad y mes de cumpleaños calculados al consultar o exportar. |
| `DATOS_PERSONALES` O–Q, T–U | Opcional | Estudios. Si se declara educación técnica o superior, carrera, institución y tipo de centro pasan a ser obligatorios. Año de egreso queda opcional. |
| `DATOS_PERSONALES` R–S | No | Columnas auxiliares de búsqueda del Excel; no se replican. |
| `DATOS_PERSONALES` V–AA | Sí | Salud, pensión, EsSalud +Vida y discapacidad. CUSPP y comisión AFP pueden faltar al envío, pero bloquean la aprobación cuando corresponda AFP. |
| `DATOS_PERSONALES` AB–AD | Sí | Departamento, provincia, distrito y dirección obligatorios; referencia opcional. |
| `DATOS_PERSONALES` AE–AO | No | GPS, plus code y vacunación excluidos de esta versión. |
| `DATOS_PERSONALES` AP–AW | Sí | Tallas de uniforme y contacto de emergencia. Cada talla exige un valor; se permite `NO APLICA` cuando corresponda. |
| `DATOS DE PAGO` A, E–J | Sí | Una cuenta de sueldo obligatoria y una CTS opcional. Si se agrega CTS, todos sus datos son obligatorios. Documento se relaciona por ID interno. |
| `DATOS DE PAGO` B–D | No | Nombres repetidos mediante fórmula; se obtienen del colaborador. |
| `DATOS DE PAGO` K | RR. HH./sistema | Activo inicia en `Sí`; no se pregunta al colaborador. |
| `DERECHOHABIENTES` A–D | No | Documento y nombres del colaborador se obtienen de la relación interna. |
| `DERECHOHABIENTES` E–I, K–M, O–U | Condicional | Se capturan para cada familiar agregado. Se exige tipo de sustento, sin archivo adjunto. Dirección y ubicación son obligatorias; referencia opcional. |
| `DERECHOHABIENTES` J, N | No | Nombre completo y edad calculados. |
| `DERECHOHABIENTES` V–W | No | GPS y plus code excluidos. |
| `DERECHOHABIENTES` X–Y | RR. HH./sistema | Activo inicia en `Sí`; bajas quedan fuera del flujo de ingreso. |

Las opciones se cargan desde `onboarding/data/catalogs.json`, construido a partir de la hoja `Listas`, las validaciones de tallas y los valores de moneda observados. Se corrigió la errata “Universtaria Incompleta” y se excluyeron de la lista de bancos los medios de pago sin cuenta/CCI y las variantes internas de canal o moneda. El catálogo inicial de moneda contiene `Soles`, que es el único valor observado en la hoja de pagos; puede ampliarse en una siguiente versión mediante el catálogo.
