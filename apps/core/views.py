import re

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import render, redirect
from django.utils import timezone

from apps.catalogo.models import Maquina
from django.db.models import Q, Value
from django.db.models.functions import Concat


#-------------------------------
# BUSCAR USUARIO
#-------------------------------
# busca usuario por username, email, nombre o nombre apellido
def resolver_usuario_login(identificador):
    texto = (identificador or '').strip()
    if not texto:
        return None

    # Coincidencia exacta por username o correo
    usuario = User.objects.filter(
        Q(username__iexact=texto) | Q(email__iexact=texto)
    ).first()
    if usuario:
        return usuario

    #  Coincidencia por nombre completo ("Nombre Apellido") o por first_name único
    usuarios_nombre = (
        User.objects.annotate(
            nombre_completo=Concat('first_name', Value(' '), 'last_name')
        )
        .filter(
            Q(nombre_completo__iexact=texto) | Q(first_name__iexact=texto)
        )
    )

    # Solo resolvemos automáticamente si hay un único resultado para evitar ambigüedad
    if usuarios_nombre.count() == 1:
        return usuarios_nombre.first()

    return None

# importa Perfil y Cliente (si existen) para guardar datos completos y bloquear cliente
try:
    from apps.usuarios.models import Cliente, Perfil
except ImportError:
    Cliente = None
    Perfil = None

# normalizar_rut reutilizable para permitir RUTs de prueba en registro
try:
    from apps.usuarios.forms import normalizar_rut
except ImportError:
    def normalizar_rut(valor):
        if not valor:
            return None
        limpio = re.sub(r'[^0-9kK]', '', valor).upper()
        if not re.fullmatch(r'\d{7,8}[0-9K]', limpio):
            return None
        cuerpo, dv = limpio[:-1], limpio[-1]
        return f"{int(cuerpo):,}".replace(',', '.') + f"-{dv}"

MAX_INTENTOS_FALLIDOS = 3


#-------------------------------
# VALIDACION DE CONTRASEÑA
#-------------------------------
#validación de contraseña segura (mínimo 8, mayúscula, minúscula, número y símbolo)
def validar_password_segura(password):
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
    return errores


#-------------------------------
# LOGIN UNIFICADO (O ADMINISTRATIVO)
#-------------------------------
def login_view(request):
    intentos_sesion = request.session.get('intentos_fallidos', {})
    usuario_ingresado = ''

    if request.method == 'POST':
        usuario_ingresado = request.POST.get('username', '').strip()
        clave = request.POST.get('password', '')

        # CAMBIADO: busca por username, correo, nombre o nombre + apellido
        usuario_obj = resolver_usuario_login(usuario_ingresado)
        clave_intento = (usuario_obj.username if usuario_obj else usuario_ingresado).lower()

        if usuario_obj and not usuario_obj.is_active:
            messages.error(
                request,
                'Esta cuenta se encuentra bloqueada o desactivada. Contacta al administrador.'
            )
            return render(request, 'core/login.html', {'username': usuario_ingresado})

        # CAMBIADO: autentica usando el username real encontrado si existe
        username_para_auth = usuario_obj.username if usuario_obj else usuario_ingresado
        user = authenticate(request, username=username_para_auth, password=clave)

        if user is not None:
            intentos_sesion.pop(clave_intento, None)
            request.session['intentos_fallidos'] = intentos_sesion
            login(request, user)

            if user.is_staff or user.is_superuser:
                return redirect('core:dashboard')
            else:
                return redirect('registro_horas:horarios')
        else:
            intentos_actuales = intentos_sesion.get(clave_intento, 0) + 1
            intentos_sesion[clave_intento] = intentos_actuales
            request.session['intentos_fallidos'] = intentos_sesion

            if usuario_obj and intentos_actuales >= MAX_INTENTOS_FALLIDOS:
                with transaction.atomic():
                    usuario_obj.is_active = False
                    usuario_obj.save(update_fields=['is_active'])
                    if Cliente is not None:
                        cliente = Cliente.objects.filter(idUsuario=usuario_obj).first()
                        if cliente and hasattr(cliente, 'estado'):
                            cliente.estado = 'desactivado'
                            cliente.save(update_fields=['estado'])
                messages.error(
                    request,
                    'Se alcanzó el límite de 3 intentos fallidos. La cuenta ha sido bloqueada.'
                )
            else:
                restantes = max(0, MAX_INTENTOS_FALLIDOS - intentos_actuales)
                messages.error(
                    request,
                    f'Usuario o contraseña incorrectos. Te quedan {restantes} intento(s) antes de bloquear la cuenta.'
                )

    return render(request, 'core/login.html', {'username': usuario_ingresado})


#-------------------------------
# BUSCAR USUARIO
#-------------------------------
# busca usuario por username, email, nombre o "nombre apellido"
def resolver_usuario_login(identificador):
    texto = (identificador or '').strip()
    if not texto:
        return None

    # 1. Coincidencia exacta por username o correo
    usuario = User.objects.filter(
        Q(username__iexact=texto) | Q(email__iexact=texto)
    ).first()
    if usuario:
        return usuario

    # 2. Coincidencia por nombre completo ("Nombre Apellido") o por first_name único
    usuarios_nombre = (
        User.objects.annotate(
            nombre_completo=Concat('first_name', Value(' '), 'last_name')
        )
        .filter(
            Q(nombre_completo__iexact=texto) | Q(first_name__iexact=texto)
        )
    )

    # Solo resolvemos automáticamente si hay un único resultado para evitar ambigüedad
    if usuarios_nombre.count() == 1:
        return usuarios_nombre.first()

    return None


#-------------------------------
# DASHBOARD ADMINISTRATIVO (Con estadísticas reales)
#-------------------------------
@login_required(login_url='core:login')  # CAMBIADO: apunta a core:login
def dashboard_core_view(request):
    """
    Vista para el Dashboard del Core administrativo con estadísticas de la BD.
    """
    if not request.user.is_staff and not request.user.is_superuser:
        logout(request)
        return redirect('core:login')

    total_usuarios_activos = User.objects.filter(is_active=True, is_staff=False).count()

    membresias_por_vencer = 0
    maquinas_operativas = "0/0"

    total_maquinas = Maquina.objects.count()
    operativas = Maquina.objects.filter(estadoDisponible=True).count()
    maquinas_operativas = f"{operativas}/{total_maquinas}"

    ofertas_activas = 0
    renovaciones_pendientes = 0
    reportes_maquinas = 0

    total_nuevos_hoy = User.objects.filter(date_joined__date=timezone.now().date()).count()

    clientes_registrados = User.objects.filter(is_staff=False).order_by('-date_joined')[:10]

    context = {
        'titulo_seccion': 'Panel de Control e Información Institucional',
        'admin_name': request.user.username,
        'total_usuarios_activos': total_usuarios_activos,
        'membresias_por_vencer': membresias_por_vencer,
        'maquinas_operativas': maquinas_operativas,
        'ofertas_activas': ofertas_activas,
        'renovaciones_pendientes': renovaciones_pendientes,
        'reportes_maquinas': reportes_maquinas,
        'total_nuevos_hoy': total_nuevos_hoy,
        'clientes_registrados': clientes_registrados,
    }

    return render(request, 'core/dashboard.html', context)


#-------------------------------
# REGISTRO DE NUEVOS CLIENTES
#-------------------------------
def registro_view(request):
    """
    Vista para el formulario de registro de nuevos clientes y guardado en BD.
    """
    if request.method == 'POST':
        # AGREGADO: lectura y validación de campos del formulario de registro
        username = request.POST.get('username', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        rut_raw = request.POST.get('rut', '').strip()
        telefono_raw = request.POST.get('telefono', '').strip()
        password1 = request.POST.get('password1', '')
        password2 = request.POST.get('password2', '')

        errores = []
        rut_formateado = normalizar_rut(rut_raw) if rut_raw else None

        if not username:
            errores.append('Debes ingresar un nombre de usuario.')
        elif User.objects.filter(username__iexact=username).exists():
            errores.append('Ese nombre de usuario ya está registrado.')

        if not first_name:
            errores.append('Debes ingresar tu nombre.')

        if not last_name:
            errores.append('Debes ingresar tu apellido.')

        try:
            validate_email(email)
        except ValidationError:
            errores.append('Debes ingresar un correo electrónico válido.')

        if email and User.objects.filter(email__iexact=email).exists():
            errores.append('Ese correo electrónico ya está registrado.')

        if rut_raw and rut_formateado is None:
            errores.append('RUT inválido. Usa un formato como 11111111-1.')
        elif rut_formateado and Perfil is not None and Perfil.objects.filter(rut=rut_formateado).exists():
            errores.append('Ese RUT ya está registrado.')

        if password1 != password2:
            errores.append('Las contraseñas no coinciden.')

        errores_clave = validar_password_segura(password1)
        if errores_clave:
            errores.append('La contraseña debe incluir: ' + ', '.join(errores_clave) + '.')

        if errores:
            for err in errores:
                messages.error(request, err)
            return render(request, 'core/registro.html', {
                'username_prev': username,
                'first_name_prev': first_name,
                'last_name_prev': last_name,
                'email_prev': email,
                'rut_prev': rut_raw,
                'telefono_prev': telefono_raw,
            })

        # AGREGADO: guardado real de User, Perfil y Cliente en la base de datos
        with transaction.atomic():
            nuevo_usuario = User.objects.create_user(
                username=username,
                email=email,
                password=password1,
                first_name=first_name,
                last_name=last_name,
                is_staff=False,
                is_active=True,
            )
            if Perfil is not None:
                Perfil.objects.create(
                    user=nuevo_usuario,
                    rut=rut_formateado or '',
                    telefono=telefono_raw,
                )
            if Cliente is not None:
                Cliente.objects.create(idUsuario=nuevo_usuario)

        messages.success(request, '¡Cuenta creada con éxito! Ya puedes iniciar sesión.')
        return redirect('core:login')

    return render(request, 'core/registro.html')


#-------------------------------
# VISTA CLIENTE (Temporal o de prueba)
#-------------------------------
def test_cliente_view(request):
    """
    Vista temporal para revisar la base y el diseño del cliente.
    """
    return render(request, 'registro_horas/horarios.html')


#-------------------------------
# CERRAR SESION
#-------------------------------
def logout_view(request):
    logout(request)
    return redirect('core:login')