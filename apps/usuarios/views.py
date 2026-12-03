from datetime import date

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from .forms import RegistroForm, UsuarioAdminForm, UsuarioEditarForm
from .models import Perfil, Cliente, Administrador

# --- ESQUELETO BASE API (para implementar CRUD con DRF) ---
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

MAX_INTENTOS_FALLIDOS = 3


def es_staff(user):
    return user.is_staff


def login_view(request):
    """Ingreso gestionado por la aplicación con bloqueo tras 3 intentos fallidos."""
    if request.user.is_authenticated:
        return redirect('usuarios:gestion_usuarios' if request.user.is_staff else 'usuarios:perfil')

    intentos_sesion = request.session.get('intentos_fallidos', {})
    username_ingresado = ''

    if request.method == 'POST':
        username_ingresado = request.POST.get('username', '').strip().lower()
        password = request.POST.get('password', '')

        usuario_obj = User.objects.filter(username__iexact=username_ingresado).first()

        if usuario_obj and not usuario_obj.is_active:
            messages.error(
                request,
                'Esta cuenta se encuentra bloqueada o desactivada. Contacta al administrador.'
            )
            return render(request, 'usuarios/login.html', {'username': username_ingresado})

        user = authenticate(request, username=username_ingresado, password=password)

        if user is not None:
            intentos_sesion.pop(username_ingresado, None)
            request.session['intentos_fallidos'] = intentos_sesion
            login(request, user)
            messages.success(request, f'¡Bienvenido/a, {user.get_full_name() or user.username}!')
            return redirect('usuarios:gestion_usuarios' if user.is_staff else 'usuarios:perfil')

        # Credenciales inválidas: sumar intento fallido
        intentos_actuales = intentos_sesion.get(username_ingresado, 0) + 1
        intentos_sesion[username_ingresado] = intentos_actuales
        request.session['intentos_fallidos'] = intentos_sesion

        if usuario_obj and intentos_actuales >= MAX_INTENTOS_FALLIDOS:
            with transaction.atomic():
                usuario_obj.is_active = False
                usuario_obj.save(update_fields=['is_active'])
                cliente = Cliente.objects.filter(idUsuario=usuario_obj).first()
                if cliente:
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
                f'Credenciales incorrectas. Te quedan {restantes} intento(s) antes de bloquear la cuenta.'
            )

    return render(request, 'usuarios/login.html', {'username': username_ingresado})


def logout_view(request):
    logout(request)
    return redirect('usuarios:login')


def registro_view(request):
    form = RegistroForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
            Cliente.objects.create(idUsuario=user)
        login(request, user)
        messages.success(request, '¡Cuenta creada!')
        return redirect('usuarios:perfil')
    return render(request, 'usuarios/registro.html', {'form': form})


@login_required
def perfil_view(request):
    return render(request, 'usuarios/perfil.html')


@login_required
@user_passes_test(es_staff, login_url='usuarios:login')
def gestion_usuarios_view(request):
    q = request.GET.get('q', '').strip()

    usuarios = User.objects.select_related('cliente', 'administrador', 'perfil') \
                           .order_by('first_name', 'last_name')
    if q:
        usuarios = usuarios.filter(cliente__isnull=False).filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) |
            Q(email__icontains=q) | Q(perfil__rut__icontains=q)
        )
    return render(request, 'usuarios/gestion_usuarios.html',
                  {'usuarios': usuarios, 'q': q, 'hoy': date.today()})


@login_required
@user_passes_test(es_staff, login_url='usuarios:login')
def crear_usuario_view(request):
    form = UsuarioAdminForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
            if form.cleaned_data['rol'] == 'administrador':
                user.is_staff = True
                user.save()
                Administrador.objects.create(
                    idUsuario=user, nivelPermiso=form.cleaned_data['nivelPermiso'])
            else:
                Cliente.objects.create(
                    idUsuario=user,
                    fechaVencimientoMembrecia=form.cleaned_data['fechaVencimientoMembrecia'])
        messages.success(request, f"Usuario '{user.get_full_name()}' creado.")
        return redirect('usuarios:gestion_usuarios')
    return render(request, 'usuarios/usuario_form.html', {'form': form})


@login_required
@user_passes_test(es_staff, login_url='usuarios:login')
def editar_usuario_view(request, id):
    usuario = get_object_or_404(User, pk=id)
    admin = Administrador.objects.filter(idUsuario=usuario).first()
    cliente = Cliente.objects.filter(idUsuario=usuario).first()
    perfil = getattr(usuario, 'perfil', None)

    if request.method == 'POST':
        form = UsuarioEditarForm(request.POST, instance=usuario, es_admin=admin is not None)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.username = user.email
                user.save()
                Perfil.objects.update_or_create(user=user, defaults={
                    'rut': form.cleaned_data['rut'],
                    'telefono': form.cleaned_data['telefono']})
                if admin:
                    admin.nivelPermiso = form.cleaned_data['nivelPermiso']
                    admin.save()
                if cliente:
                    cliente.fechaVencimientoMembrecia = form.cleaned_data['fechaVencimientoMembrecia']
                    cliente.save()
            messages.success(request, f"Usuario '{user.get_full_name()}' actualizado.")
            return redirect('usuarios:gestion_usuarios')
    else:
        form = UsuarioEditarForm(instance=usuario, es_admin=admin is not None, initial={
            'rut': perfil.rut if perfil else '',
            'telefono': perfil.telefono if perfil else '',
            'nivelPermiso': admin.nivelPermiso if admin else '',
            'fechaVencimientoMembrecia': cliente.fechaVencimientoMembrecia if cliente else None})

    return render(request, 'usuarios/usuario_editar.html', {
        'form': form, 'usuario': usuario,
        'titulo_accion': 'Editar Usuario', 'boton_texto': 'Actualizar'})


@login_required
@user_passes_test(es_staff, login_url='usuarios:login')
def eliminar_usuario_view(request, id):
    usuario = get_object_or_404(User, pk=id)

    if usuario == request.user:
        messages.error(request, 'No puedes eliminar tu propia cuenta.')
        return redirect('usuarios:gestion_usuarios')

    if request.method == 'POST':
        nombre = usuario.get_full_name()
        usuario.delete()
        messages.success(request, f"Usuario '{nombre}' eliminado.")
        return redirect('usuarios:gestion_usuarios')

    return render(request, 'usuarios/usuario_confirmar_eliminar.html', {'usuario': usuario})


@login_required
@user_passes_test(es_staff, login_url='usuarios:login')
@require_POST
def cambiar_estado_cliente_view(request, id):
    cliente = get_object_or_404(Cliente, pk=id)
    cliente.estado = 'desactivado' if cliente.estado == 'activo' else 'activo'
    cliente.save()
    cliente.idUsuario.is_active = (cliente.estado == 'activo')
    cliente.idUsuario.save()
    messages.success(request, f"Cliente '{cliente.idUsuario.get_full_name()}': {cliente.get_estado_display()}.")
    return redirect('usuarios:gestion_usuarios')

#-------------------------------
# AGREGAR AQUI EL CRUD
#-------------------------------