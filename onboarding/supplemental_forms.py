from decimal import Decimal

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from .forms import YES_NO, catalog_choices
from .models import Employee, FamilyMember
from .supplemental import DEPENDENCIES, EXCLUSIVE, FIELDS, OPTIONAL, SECTIONS
from .validators import InputRulesMixin, MEASURE_LIMITS


class SupplementalForm(InputRulesMixin, forms.ModelForm):
    class Meta:
        model = Employee
        fields = [name for name, _, _ in FIELDS]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.active_sections = set()
        for name, _, kind in FIELDS:
            if kind == 'bool' and isinstance(self.initial.get(name), bool):
                self.initial[name] = 'true' if self.initial[name] else 'false'

        for name, label, kind in FIELDS:
            if kind == 'bool':
                field = forms.TypedChoiceField(choices=YES_NO, coerce=lambda x: x == 'true', empty_value=None, required=False)
            elif kind in ('choice', 'multi'):
                choices = catalog_choices(name)
                field = (forms.MultipleChoiceField(choices=choices[1:], widget=forms.CheckboxSelectMultiple, required=False)
                         if kind == 'multi' else forms.ChoiceField(choices=choices, required=False))
            elif kind in ('measure', 'percent'):
                minimum, maximum = MEASURE_LIMITS[name] if kind == 'measure' else (0, 100)
                field = forms.DecimalField(max_digits=7, decimal_places=2, min_value=Decimal(minimum),
                                           max_value=Decimal(maximum), required=False,
                                           widget=forms.NumberInput(attrs={'step': '0.01'}))
            else:
                field = forms.CharField(max_length=1000 if kind == 'text' else 180, required=False,
                                        widget=forms.Textarea(attrs={'rows': 3}) if kind == 'text' else forms.TextInput)
            field.label = label
            if name in DEPENDENCIES:
                parent, expected = DEPENDENCIES[name]
                field.widget.attrs.update({'data-depends-on': parent, 'data-depends-value': expected})
                if name not in OPTIONAL:
                    field.widget.attrs['data-conditionally-required'] = 'true'
            self.fields[name] = field
            if kind == 'measure':
                field.help_text = f"Entre {minimum} y {maximum}; hasta dos decimales."
        self.configure_input_rules()
        self.fields['fixed_expenses'].help_text = 'Alimentación, alquiler, servicios y educación. Ambos porcentajes deben sumar 100 %.'
        self.fields['variable_expenses'].help_text = 'Deudas, salud, movilidad, viajes, etc. Ambos porcentajes deben sumar 100 %.'
        self.fields['leisure_activities'].help_text = 'Por ejemplo: deporte, lectura, música, baile, cine, manualidades o actividades familiares. Si no realiza actividades, escriba «Ninguna».'
        for title, fields in SECTIONS:
            active = self.instance.form_version >= 2 or any(
                getattr(self.instance, name) not in (None, '', []) or
                (self.is_bound and self.data.get(self.add_prefix(name)) not in (None, '', []))
                for name, _, _ in fields
            )
            if active:
                self.active_sections.add(title)
                for name, _, _ in fields:
                    if name not in OPTIONAL and name not in DEPENDENCIES:
                        self.fields[name].required = True
        if self.instance.form_version < 2:
            self.fields['register_family'].help_text = 'Registro anterior: puede dejar una sección nueva sin completar. Si la inicia, complete sus campos obligatorios.'
        for field in self.fields.values():
            if isinstance(field, forms.MultipleChoiceField) and field.required:
                field.widget.attrs['data-min-selection'] = 'true'

    def groups(self):
        return [(title, [self[name] for name, _, _ in fields]) for title, fields in SECTIONS]

    def clean(self):
        data = super().clean()
        # Dependency order matters: conditions are cleared before testing "Otras".
        for name, (parent, expected) in DEPENDENCIES.items():
            value = data.get(parent)
            if parent == 'disability':
                value = self.data.get('emp-disability') == 'true' if self.is_bound else self.instance.disability
            enabled = value is True if expected == 'true' else (expected in value if isinstance(value, list) else value == expected)
            if not enabled:
                data[name] = [] if name == 'health_conditions' else ''
                # The field is optional in isolation; obsolete dependent data is discarded.
                self._errors.pop(name, None)
            elif name not in OPTIONAL and not data.get(name) and name not in self.errors:
                self.add_error(name, 'Complete este dato para la respuesta seleccionada.')
        for name in ('housing_services', 'community_problems'):
            values = data.get(name) or []
            if EXCLUSIVE.intersection(values) and len(values) > 1:
                self.add_error(name, 'Seleccione esta respuesta sola, sin combinarla con otras opciones.')
        fixed, variable = data.get('fixed_expenses'), data.get('variable_expenses')
        if fixed is not None and variable is not None and fixed + variable != Decimal('100'):
            self.add_error('variable_expenses', 'Los gastos fijos y variables deben sumar 100 %.')
        return data


class FamilyMemberForm(InputRulesMixin, forms.ModelForm):
    relationship = forms.ChoiceField(label='Parentesco')
    lives_with_employee = forms.TypedChoiceField(label='¿Vive con usted?', choices=YES_NO, coerce=lambda x: x == 'true')
    financially_dependent = forms.TypedChoiceField(label='¿Depende económicamente de usted?', choices=YES_NO, coerce=lambda x: x == 'true')

    class Meta:
        model = FamilyMember
        fields = ['relationship', 'relationship_detail', 'full_name', 'occupation', 'birth_date', 'lives_with_employee', 'financially_dependent']
        labels = {'relationship_detail': 'Otro parentesco: detalle', 'full_name': 'Nombre completo', 'occupation': 'Ocupación', 'birth_date': 'Fecha de nacimiento'}
        widgets = {'birth_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
                   'relationship_detail': forms.Textarea(attrs={'rows': 2}), 'occupation': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('lives_with_employee', 'financially_dependent'):
            if isinstance(self.initial.get(name), bool):
                self.initial[name] = 'true' if self.initial[name] else 'false'
        self.fields['relationship'].choices = catalog_choices('family_relationship')
        self.fields['relationship_detail'].widget.attrs.update({'data-depends-on': 'relationship', 'data-depends-value': 'Otro', 'data-conditionally-required': 'true'})
        self.fields['occupation'].help_text = 'Por ejemplo: estudiante, jubilado/a o trabajo del hogar.'
        self.fields['birth_date'].widget.attrs['max'] = timezone.localdate().isoformat()

    def clean_birth_date(self):
        value = self.cleaned_data.get('birth_date')
        if value and value > timezone.localdate():
            raise forms.ValidationError('La fecha no puede ser futura.')
        return value

    def clean(self):
        data = super().clean()
        if data.get('relationship') == 'Otro':
            if not data.get('relationship_detail'):
                self.add_error('relationship_detail', 'Indique el parentesco.')
        else:
            data['relationship_detail'] = ''
            self._errors.pop('relationship_detail', None)
        return data


class BaseFamilyFormSet(BaseInlineFormSet):
    register_family = None

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        rows = [form for form in self.forms if form.cleaned_data and not form.cleaned_data.get('DELETE')]
        for form in self.forms:
            member = form.cleaned_data.get('id') if hasattr(form, 'cleaned_data') else None
            if member and member.employee_id != self.instance.pk:
                raise forms.ValidationError('Seleccione un familiar de este colaborador.')
        removed_ids = {form.instance.pk for form in self.forms if form.cleaned_data.get('DELETE')}
        persisted_ids = set(self.get_queryset().values_list('pk', flat=True)) if self.instance.pk else set()
        has_family = bool(rows or persisted_ids - removed_ids)
        if self.register_family is True and not has_family:
            raise forms.ValidationError('Agregue al menos un familiar o indique que no registrará familiares.')
        if self.register_family is not True and has_family:
            raise forms.ValidationError('Para conservar familiares, responda Sí a «¿Registrará datos de familiares?». Para quitarlos, use Quitar.')


FamilyMemberFormSet = inlineformset_factory(Employee, FamilyMember, form=FamilyMemberForm, formset=BaseFamilyFormSet,
                                           extra=0, can_delete=True, max_num=100, validate_max=True)
