# Matriz de validaciones

Reglas compartidas por registro público y edición de RR. HH. El servidor es la autoridad incluso sin JavaScript. Las longitudes indicadas son máximos en caracteres, salvo indicación contraria. Texto libre: se recortan espacios exteriores y se rechazan controles Unicode Cc/Cf/Cs, excepto salto de línea, retorno y tabulación. Nombres personales: letras Unicode, marcas de acento, espacios, apóstrofos rectos/curvos y guiones; al menos una letra.

Las pruebas están en `onboarding/test_validations.py` y `onboarding/tests.py`. **Base** = valor válido, vacío según obligatoriedad, longitud excesiva cuando aplica y opción inventada para selecciones. **Documentos**, **Nombres**, **Teléfonos**, **Edad**, **Egreso**, **Pagos**, **Medidas** y **Controles** designan las pruebas específicas del mismo archivo. **Condiciones** y **Flujo** designan las pruebas de dependencias, exclusión, porcentajes, duplicados, historial y transacciones de ambos archivos.

## Colaborador

| Campo | Obligatorio | Longitud | Formato / condición | Pruebas |
| --- | --- | --- | --- | --- |
| `document_type` | Sí | 60 | Catálogo activo: document_type | Base |
| `document_number` | Sí | 24 | DNI: 8 dígitos ASCII; otros: 4–24 letras A–Z, números o guiones. Se eliminan espacios y convierte a mayúsculas. Único por tipo | Base, Documentos, Flujo |
| `paternal_surname` | Sí | 100 | Nombre personal | Base, Nombres |
| `maternal_surname` | No | 100 | Nombre personal | Base, Nombres |
| `given_names` | Sí | 140 | Nombre personal | Base, Nombres |
| `sex` | Sí | 30 | Catálogo activo: sex | Base |
| `nationality` | Sí | 80 | Catálogo activo: nationality | Base |
| `birth_date` | Sí | — | Fecha válida; edad de 18 a 60 años cumplidos, fecha de Lima | Base, Edad |
| `marital_status` | Sí | 40 | Catálogo activo: marital_status | Base |
| `phone` | Sí | 24 | 9 dígitos ASCII, inicia en 9; +51 opcional, espacios/guiones; se guarda sin prefijo ni separadores; único | Base, Teléfonos |
| `email` | Sí | 254 | Correo válido, normalizado a minúsculas; único sin distinguir mayúsculas | Base, Flujo |
| `education_level` | No | 100 | Catálogo activo: education_level; obligatorio si se completan otros datos de estudios | Base |
| `career` | Sí para estudios técnicos/superiores | 180 | Texto libre | Base, Controles |
| `institution` | Sí para estudios técnicos/superiores | 180 | Texto libre | Base, Controles |
| `training_center_type` | Sí para estudios técnicos/superiores | 60 | Catálogo activo: training_center_type | Base |
| `graduation_year` | No | — | Opcional: 4 dígitos ASCII, entre año de nacimiento y año actual | Base, Egreso |
| `health_plan` | No | 70 | Catálogo activo: health_plan; solo RR. HH., ignorado en POST público | Base |
| `pension_regime` | Sí | 90 | Catálogo activo: pension_regime | Base |
| `pension_commission` | No | 30 | Catálogo activo: pension_commission; se limpia sin AFP; requerido para aprobar o conservar aprobación AFP; solo RR. HH., ignorado en POST público | Base |
| `cuspp` | No | 30 | Texto libre; se limpia sin AFP; requerido para aprobar o conservar aprobación AFP; solo RR. HH., ignorado en POST público | Base, Controles |
| `essalud_vida` | No | — | Selección true/false; vacío solo cuando es opcional; solo RR. HH., ignorado en POST público | Base |
| `disability` | Sí | — | Selección true/false; vacío solo cuando es opcional | Base |
| `department` | Sí | 80 | Ubicación del catálogo, coherente con sus niveles superiores | Base, Flujo |
| `province` | Sí | 80 | Ubicación del catálogo, coherente con sus niveles superiores | Base, Flujo |
| `district` | Sí | 80 | Ubicación del catálogo, coherente con sus niveles superiores | Base, Flujo |
| `address` | Sí | 240 | Texto libre | Base, Controles |
| `address_reference` | No | 240 | Texto libre | Base, Controles |
| `shirt_size` | Sí | 20 | Catálogo activo: uniform_alpha | Base |
| `jacket_size` | Sí | 20 | Catálogo activo: uniform_alpha | Base |
| `glove_size` | Sí | 20 | Catálogo activo: uniform_alpha | Base |
| `pants_size` | Sí | 20 | Catálogo activo: uniform_pants | Base |
| `shoe_size` | Sí | 20 | Catálogo activo: uniform_shoes | Base |
| `emergency_name` | Sí | 180 | Nombre personal | Base, Nombres |
| `emergency_relationship` | Sí | 80 | Texto libre | Base, Controles |
| `emergency_phone` | Sí | 24 | 9 dígitos ASCII, inicia en 9; +51 opcional, espacios/guiones; se guarda sin prefijo ni separadores | Base, Teléfonos |

## Cuentas de sueldo y CTS

Sueldo obligatorio. CTS solo RR. HH.: completamente vacía es válida; si se inicia, todos sus campos son obligatorios. Números almacenados como texto para conservar ceros iniciales.

| Campo | Obligatorio | Longitud | Formato / condición | Pruebas |
| --- | --- | --- | --- | --- |
| `bank` | Sí, si hay cuenta | 100 | Catálogo activo: bank | Base, Pagos |
| `account_type` | Sí, si hay cuenta | 60 | Catálogo activo: account_type | Base, Pagos |
| `account_number` | Sí, si hay cuenta | 40 | 6–40 dígitos ASCII | Base, Pagos |
| `cci` | Sí, si hay cuenta | 40 | Exactamente 20 dígitos ASCII | Base, Pagos |
| `currency` | Sí, si hay cuenta | 20 | Catálogo activo: currency | Base, Pagos |

## Derechohabientes

Agregar filas es opcional. Cada fila conservada exige sus campos obligatorios; documento único por colaborador.

| Campo | Obligatorio | Longitud | Formato / condición | Pruebas |
| --- | --- | --- | --- | --- |
| `document_type` | Sí | 60 | Catálogo activo: document_type | Base |
| `document_number` | Sí | 24 | Mismas reglas de documento del colaborador | Base, Flujo |
| `paternal_surname` | Sí | 100 | Nombre personal | Base, Nombres |
| `maternal_surname` | No | 100 | Nombre personal | Base, Nombres |
| `given_names` | Sí | 140 | Nombre personal | Base, Nombres |
| `sex` | Sí | 30 | Catálogo activo: sex | Base |
| `nationality` | Sí | 80 | Catálogo activo: nationality | Base |
| `birth_date` | Sí | — | Fecha válida anterior a hoy; se permiten menores | Base, Flujo |
| `relationship` | Sí | 90 | Catálogo activo: relationship | Base |
| `supporting_document` | Sí | 180 | Catálogo activo: supporting_document | Base |
| `health_plan` | Sí | 70 | Catálogo activo: health_plan | Base |
| `disability` | Sí | — | Selección true/false | Base |
| `department` | Sí | 80 | Ubicación coherente con sus niveles superiores | Base, Flujo |
| `province` | Sí | 80 | Ubicación coherente con sus niveles superiores | Base, Flujo |
| `district` | Sí | 80 | Ubicación coherente con sus niveles superiores | Base, Flujo |
| `address` | Sí | 240 | Texto libre | Base, Controles |
| `address_reference` | No | 240 | Texto libre | Base, Controles |

## Familiares

Si declara registrar familiares, debe conservar al menos uno. Las filas existentes deben pertenecer al colaborador; no se eliminan por omisión.

| Campo | Obligatorio | Longitud | Formato / condición | Pruebas |
| --- | --- | --- | --- | --- |
| `relationship` | Sí | 180 | Catálogo activo family_relationship | Base |
| `relationship_detail` | Si parentesco Otro | 1000 | Texto libre; se limpia con otros parentescos | Base, Condiciones |
| `full_name` | Sí | 180 | Nombre personal | Base, Nombres |
| `occupation` | No | 1000 | Texto libre | Base, Controles |
| `birth_date` | No | — | Fecha válida, no futura; se permiten menores | Base, Flujo |
| `lives_with_employee` | Sí | — | Selección true/false | Base |
| `financially_dependent` | Sí | — | Selección true/false | Base |

## Apartados adicionales

Registros versión 2: preguntas obligatorias salvo las señaladas como opcionales. Versión 1: una sección vacía puede quedar pendiente; al iniciarla se exigen sus campos. Los detalles inactivos se descartan, incluso si se envían manipulados.

| Campo | Obligatorio | Longitud | Formato / condición | Pruebas |
| --- | --- | --- | --- | --- |
| `register_family` | Sí | — | Selección true/false | Base, Condiciones |
| `has_conditions` | Sí | — | Selección true/false | Base, Condiciones |
| `health_conditions` | Si has_conditions = true | — | Una o más opciones del catálogo activo health_conditions | Base, Condiciones |
| `conditions_detail` | Si health_conditions = Otras | 1000 | Texto libre | Base, Condiciones, Controles |
| `has_allergies` | Sí | — | Selección true/false | Base, Condiciones |
| `allergies_detail` | Si has_allergies = true | 1000 | Texto libre | Base, Condiciones, Controles |
| `has_infections` | Sí | — | Selección true/false | Base, Condiciones |
| `infections_detail` | Si has_infections = true | 1000 | Texto libre | Base, Condiciones, Controles |
| `has_operations` | Sí | — | Selección true/false | Base, Condiciones |
| `operations_detail` | Si has_operations = true | 1000 | Texto libre | Base, Condiciones, Controles |
| `has_treatment` | Sí | — | Selección true/false | Base, Condiciones |
| `treatment_detail` | Si has_treatment = true | 1000 | Texto libre | Base, Condiciones, Controles |
| `height_cm` | No | 2 decimales | 120–230 cm | Base, Medidas |
| `weight_kg` | No | 2 decimales | 40–120 kg | Base, Medidas |
| `blood_group` | No | 180 | Catálogo activo blood_group | Base, Condiciones |
| `disability_detail` | No | 1000 | Texto libre | Base, Condiciones, Controles |
| `housing_type` | Sí | 180 | Catálogo activo housing_type | Base, Condiciones |
| `housing_type_detail` | Si housing_type = Otra | 1000 | Texto libre | Base, Condiciones, Controles |
| `housing_zone` | Sí | 180 | Catálogo activo housing_zone | Base, Condiciones |
| `housing_zone_detail` | Si housing_zone = Otra | 1000 | Texto libre | Base, Condiciones, Controles |
| `housing_services` | Sí | — | Una o más opciones del catálogo activo housing_services; Ninguno/No lo sé/Prefiero no responder no se combinan con otras | Base, Condiciones |
| `housing_materials` | Sí | — | Una o más opciones del catálogo activo housing_materials | Base, Condiciones |
| `housing_materials_detail` | Si housing_materials = Otro | 1000 | Texto libre | Base, Condiciones, Controles |
| `community_problems` | Sí | — | Una o más opciones del catálogo activo community_problems; Ninguno/No lo sé/Prefiero no responder no se combinan con otras | Base, Condiciones |
| `community_problems_detail` | Si community_problems = Otros | 1000 | Texto libre | Base, Condiciones, Controles |
| `income_contributors` | Sí | — | Una o más opciones del catálogo activo income_contributors | Base, Condiciones |
| `income_contributors_detail` | Si income_contributors = Otras personas | 1000 | Texto libre | Base, Condiciones, Controles |
| `business_income` | Sí | — | Selección true/false | Base, Condiciones |
| `fixed_expenses` | Sí | 2 decimales | 0–100; fijos + variables = 100 exactos | Base, Condiciones |
| `variable_expenses` | Sí | 2 decimales | 0–100; fijos + variables = 100 exactos | Base, Condiciones |
| `social_club` | Sí | — | Selección true/false | Base, Condiciones |
| `social_club_name` | Si social_club = true | 180 | Texto libre; admite números y puntuación en nombres de organizaciones | Base, Condiciones, Controles |
| `sports_club` | Sí | — | Selección true/false | Base, Condiciones |
| `sports_club_name` | Si sports_club = true | 180 | Texto libre; admite números y puntuación en nombres de organizaciones | Base, Condiciones, Controles |
| `political_group` | Sí | — | Selección true/false | Base, Condiciones |
| `political_group_name` | Si political_group = true | 180 | Texto libre; admite números y puntuación en nombres de organizaciones | Base, Condiciones, Controles |
| `community_role` | Sí | — | Selección true/false | Base, Condiciones |
| `community_role_name` | Si community_role = true | 180 | Texto libre; admite números y puntuación en nombres de organizaciones | Base, Condiciones, Controles |
| `community_position` | No | 180 | Texto libre; admite números y puntuación en nombres de organizaciones | Base, Condiciones, Controles |
| `leisure_activities` | Sí | 1000 | Texto libre | Base, Condiciones, Controles |

## Alcance y compatibilidad

- No cambia el esquema ni las rutas. No se reescriben datos históricos; al guardar en RR. HH. se aplican las reglas actuales, por lo que valores antiguos fuera de rango deben corregirse.
- Los campos internos (`status`, `review_note`, fechas del sistema, versión, salud/pensión interna y cuenta CTS) no pueden asignarse desde el registro público.
- Ante errores se muestran mensajes junto al campo, se conservan entradas y no se guardan registros parciales ni eventos de edición. Los duplicados públicos conservan la respuesta genérica existente.
- Se comprueba formato y coherencia, no identidad, existencia del teléfono/correo, titularidad bancaria ni veracidad de descripciones. No se añaden reglas de edad a derechohabientes por parentesco ni formatos bancarios por entidad.
- CCI de 20 dígitos: [Banco de la Nación](https://www.gob.pe/institucion/bn/noticias/1357021-que-es-el-codigo-interbancario-cci-y-por-que-debes-conocerlo).
