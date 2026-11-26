"""Definitions shared by supplemental forms, review and exports."""
CATALOGS = {
    'family_relationship': ['Padre', 'Madre', 'Cónyuge/conviviente', 'Hijo/a', 'Otro'],
    'health_conditions': ['Diabetes', 'Hipertensión arterial', 'Asma', 'Epilepsia', 'Hernias', 'Otras'],
    'blood_group': ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', 'No lo sé'],
    'housing_type': ['Propia', 'Alquilada', 'De padres/familiares', 'Vivienda en asentamiento informal', 'Otra'],
    'housing_zone': ['Residencial', 'Cooperativa/asociación', 'Barrio', 'Asentamiento humano', 'Otra'],
    'housing_services': ['Agua', 'Desagüe', 'Luz', 'Internet', 'Cable', 'Ninguno'],
    'housing_materials': ['Ladrillo', 'Madera', 'Barro', 'Quincha', 'Esteras', 'Otro'],
    'community_problems': ['Drogadicción', 'Alcoholismo', 'Pandillas', 'Robos', 'Violencia familiar', 'Abusos', 'Otros', 'Ninguno', 'No lo sé', 'Prefiero no responder'],
    'income_contributors': ['Usted', 'Cónyuge/conviviente', 'Otras personas'],
}
# name, visible label, kind. All fields are nullable/blank in storage for legacy records.
SECTIONS = [
    ('Datos familiares', [('register_family', '¿Registrará datos de familiares?', 'bool')]),
    ('Datos de salud', [
        ('has_conditions', '¿Tiene enfermedades o condiciones de salud?', 'bool'),
        ('health_conditions', 'Enfermedades o condiciones', 'multi'),
        ('conditions_detail', 'Otras enfermedades o condiciones: detalle', 'text'),
        ('has_allergies', '¿Tiene alergias?', 'bool'), ('allergies_detail', '¿A qué tiene alergia? Indique el detalle', 'text'),
        ('has_infections', '¿Tiene infecciones actualmente?', 'bool'), ('infections_detail', 'Detalle de infecciones actuales', 'text'),
        ('has_operations', '¿Ha tenido operaciones?', 'bool'), ('operations_detail', 'Detalle de operaciones anteriores', 'text'),
        ('has_treatment', '¿Recibe tratamiento actualmente?', 'bool'), ('treatment_detail', 'Detalle del tratamiento actual', 'text'),
        ('height_cm', 'Estatura (cm)', 'measure'), ('weight_kg', 'Peso (kg)', 'measure'),
        ('blood_group', 'Grupo sanguíneo', 'choice'), ('disability_detail', 'Detalle de discapacidad (opcional)', 'text'),
    ]),
    ('Vivienda y comunidad', [
        ('housing_type', 'Tipo de vivienda', 'choice'), ('housing_type_detail', 'Otro tipo de vivienda: detalle', 'text'),
        ('housing_zone', 'Zona donde vive', 'choice'), ('housing_zone_detail', 'Otra zona: detalle', 'text'),
        ('housing_services', 'Servicios disponibles', 'multi'),
        ('housing_materials', 'Materiales de vivienda', 'multi'), ('housing_materials_detail', 'Otros materiales: detalle', 'text'),
        ('community_problems', 'Problemas que ocurren en su comunidad', 'multi'), ('community_problems_detail', 'Otros problemas: detalle', 'text'),
    ]),
    ('Economía', [
        ('income_contributors', '¿Quiénes aportan ingresos al hogar?', 'multi'), ('income_contributors_detail', 'Otras personas que aportan: detalle', 'text'),
        ('business_income', '¿El hogar recibe ingresos de un negocio propio?', 'bool'),
        ('fixed_expenses', 'Gastos fijos (%)', 'percent'), ('variable_expenses', 'Gastos variables (%)', 'percent'),
    ]),
    ('Relaciones sociales', [
        ('social_club', '¿Pertenece a algún club social o regional?', 'bool'), ('social_club_name', 'Nombre del club social o regional', 'name'),
        ('sports_club', '¿Pertenece a algún club deportivo?', 'bool'), ('sports_club_name', 'Nombre del club deportivo', 'name'),
        ('political_group', '¿Pertenece a algún grupo político o de ideología?', 'bool'), ('political_group_name', 'Nombre del grupo político o de ideología', 'name'),
        ('community_role', '¿Ejerce funciones de representación en su comunidad?', 'bool'), ('community_role_name', 'Nombre de la organización comunitaria', 'name'),
        ('community_position', 'Cargo comunitario (opcional)', 'name'),
    ]),
    ('Ocio, cultura y recreación', [('leisure_activities', '¿Qué actividades realiza en su tiempo libre?', 'text')]),
]
FIELDS = [field for _, fields in SECTIONS for field in fields]
DEPENDENCIES = {
    'health_conditions': ('has_conditions', 'true'),
    'conditions_detail': ('health_conditions', 'Otras'),
    'allergies_detail': ('has_allergies', 'true'), 'infections_detail': ('has_infections', 'true'),
    'operations_detail': ('has_operations', 'true'), 'treatment_detail': ('has_treatment', 'true'),
    'disability_detail': ('disability', 'true'),
    'housing_type_detail': ('housing_type', 'Otra'), 'housing_zone_detail': ('housing_zone', 'Otra'),
    'housing_materials_detail': ('housing_materials', 'Otro'), 'community_problems_detail': ('community_problems', 'Otros'),
    'income_contributors_detail': ('income_contributors', 'Otras personas'),
    'social_club_name': ('social_club', 'true'), 'sports_club_name': ('sports_club', 'true'),
    'political_group_name': ('political_group', 'true'), 'community_role_name': ('community_role', 'true'),
    'community_position': ('community_role', 'true'),
}
OPTIONAL = {'height_cm', 'weight_kg', 'blood_group', 'disability_detail', 'community_position'}
EXCLUSIVE = {'Ninguno', 'No lo sé', 'Prefiero no responder'}


def display_value(value):
    if value is None or value == '' or value == []:
        return 'Sin completar'
    if isinstance(value, bool):
        return 'Sí' if value else 'No'
    if isinstance(value, list):
        return ', '.join(value)
    return str(value)


def review_sections(employee):
    sections = []
    displayed = {}
    for title, fields in SECTIONS:
        rows = []
        for name, label, _ in fields:
            text = display_value(getattr(employee, name))
            if name in DEPENDENCIES:
                parent, expected = DEPENDENCIES[name]
                value = getattr(employee, parent)
                inapplicable = (value is False if expected == 'true' else
                                bool(value) and (expected not in value if isinstance(value, list) else value != expected))
                if inapplicable or displayed.get(parent) == 'No corresponde':
                    text = 'No corresponde'
            displayed[name] = text
            rows.append((label, text))
        sections.append((title, rows))
    return sections
