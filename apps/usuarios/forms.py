import re
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Perfil


# CAMBIADO: acepta RUTs de prueba (7-8 dígitos + DV) sin exigir cálculo Módulo 11
def normalizar_rut(valor):
    if not valor:
        return None
    limpio = re.sub(r'[^0-9kK]', '', valor).upper()
    if not re.fullmatch(r'\d{7,8}[0-9K]', limpio):
        return None
    cuerpo, dv = limpio[:-1], limpio[-1]
    return f"{int(cuerpo):,}".replace(',', '.') + f"-{dv}"


def normalizar_telefono(valor):
    digitos = re.sub(r'\D', '', valor)
    if len(digitos) != 9 or not digitos.startswith('9'):
        return None
    return f"{digitos[0]} {digitos[1:5]} {digitos[5:]}"


class PerfilCleanMixin:
    """Validaciones clean_() compartidas (RUT, teléfono, correo único)."""

    # CORREGIDO: indentado dentro de PerfilCleanMixin
    def clean_rut(self):
        rut = normalizar_rut(self.cleaned_data.get('rut', ''))
        if rut is None:
            raise forms.ValidationError(
                'RUT inválido. Escríbelo con 7 u 8 dígitos y dígito verificador. Ejemplo: 11111111-1'
            )
        if Perfil.objects.filter(rut=rut).exclude(user_id=self.instance.pk).exists():
            raise forms.ValidationError('Este RUT ya está registrado.')
        return rut

    def clean_telefono(self):
        tel = normalizar_telefono(self.cleaned_data.get('telefono', ''))
        if tel is None:
            raise forms.ValidationError('Celular inválido. Ejemplo: 9 8765 4321')
        return tel

    def clean_email(self):
        email = self.cleaned_data.get('email', '').lower()
        if User.objects.filter(username=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Este correo ya está registrado.')
        return email


def _campo_fecha():
    return forms.DateField(
        required=False,
        label='Vencimiento de membresía (solo clientes)',
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
    )


def _ctl(placeholder=''):
    return forms.TextInput(attrs={'class': 'form-control', 'placeholder': placeholder})


class RegistroForm(PerfilCleanMixin, UserCreationForm):
    first_name = forms.CharField(label='Nombre', widget=_ctl('Nombre'))
    last_name = forms.CharField(label='Apellido', widget=_ctl('Apellido'))
    email = forms.EmailField(
        label='Correo',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'ejemplo@correo.cl'}),
    )
    rut = forms.CharField(label='RUT', widget=_ctl('11111111-1'))
    telefono = forms.CharField(label='Teléfono', widget=_ctl('9 8765 4321'))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre in ('password1', 'password2'):
            self.fields[nombre].widget.attrs['class'] = 'form-control'

    # CORREGIDO: validación en clean() compatible con Django 6.1 (evita super().clean_password2)
    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Las contraseñas no coinciden.')

        password = password2 or password1
        if password:
            errores = []
            if len(password) < 8:
                errores.append('al menos 8 caracteres')
            if not re.search(r'[A-Z]', password):
                errores.append('al menos una letra mayúscula')
            if not re.search(r'[a-z]', password):
                errores.append('al menos una letra minúscula')
            if not re.search(r'\d', password):
                errores.append('al menos un número')
            if not re.search(r'[^A-Za-z0-9]', password):
                errores.append('al menos un símbolo')

            if errores:
                self.add_error(
                    'password2',
                    'La contraseña debe incluir: ' + ', '.join(errores) + '.'
                )

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = user.email
        user.save()
        Perfil.objects.create(
            user=user,
            rut=self.cleaned_data['rut'],
            telefono=self.cleaned_data['telefono'],
        )
        return user


class UsuarioAdminForm(RegistroForm):
    ROLES = [('cliente', 'Cliente'), ('administrador', 'Administrador')]
    PERMISOS = [
        ('', '---------'),
        ('Acceso Total', 'Acceso Total'),
        ('Acceso Recepción', 'Acceso Recepción'),
    ]

    rol = forms.ChoiceField(
        choices=ROLES,
        label='Rol',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    nivelPermiso = forms.ChoiceField(
        choices=PERMISOS,
        required=False,
        label='Nivel de permiso (solo administradores)',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    fechaVencimientoMembrecia = _campo_fecha()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('rol') == 'administrador' and not cleaned.get('nivelPermiso'):
            self.add_error('nivelPermiso', 'Indica el nivel de permiso del administrador.')
        return cleaned


class UsuarioEditarForm(PerfilCleanMixin, forms.ModelForm):
    rut = forms.CharField(label='RUT', widget=_ctl())
    telefono = forms.CharField(label='Teléfono', widget=_ctl())
    nivelPermiso = forms.ChoiceField(
        choices=UsuarioAdminForm.PERMISOS,
        label='Nivel de permiso',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')
        labels = {'first_name': 'Nombre', 'last_name': 'Apellido', 'email': 'Correo'}
        widgets = {
            'first_name': _ctl(),
            'last_name': _ctl(),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }

    fechaVencimientoMembrecia = _campo_fecha()

    def __init__(self, *args, es_admin=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not es_admin:
            del self.fields['nivelPermiso']
        else:
            del self.fields['fechaVencimientoMembrecia']