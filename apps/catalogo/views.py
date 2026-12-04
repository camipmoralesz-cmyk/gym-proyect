# Utilidades de Django para renderizar páginas HTML y redirigir al usuario
from django.shortcuts import render, redirect, get_object_or_404

# Herramientas de autenticación y seguridad (control de acceso y verificación de identidad)
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate

# Modelos propios de tu aplicación (en este caso, el modelo de máquinas)
from .models import Maquina
from .serializers import MaquinaSerializer

# Herramientas del sistema para el almacenamiento y gestión de archivos
from django.core.files.storage import FileSystemStorage

# --- ESQUELETO BASE API (para implementar CRUD con DRF) ---
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

#-------------------------------
# LISTA DE TODAS LAS MAQUINAS (ADMIN)
#-------------------------------
def lista_maquinas_admin(request):
    maquinas = Maquina.objects.all()
    context = {
        'maquinas': maquinas
    }
    # CORREGIDO: Ahora sí le pasamos el context para que el admin las vea
    return render(request, 'catalogo/catalogo_maquinas_adm.html', context)

#-------------------------------
# CREAR MAQUINA NUEVA
#-------------------------------
@login_required(login_url='usuarios:login')
def crear_maquina(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre')
        descripcion = request.POST.get('descripcion')
        instruccionesUso = request.POST.get('instruccionesUso')
        estado_str = request.POST.get('estadoDisponible')
        estadoDisponible = True if estado_str == 'True' else False
        
        # Procesamiento del archivo de imagen
        imagen_url = ''
        if request.FILES.get('imagen'):
            imagen_archivo = request.FILES['imagen']
            fs = FileSystemStorage()
            filename = fs.save(f"maquinas/{imagen_archivo.name}", imagen_archivo)
            imagen_url = fs.url(filename) # Guarda la ruta 

        # Creamos y guardamos el registro en la base de datos MySQL
        Maquina.objects.create(
            nombre=nombre,
            descripcion=descripcion,
            instruccionesUso=instruccionesUso,
            estadoDisponible=estadoDisponible,
            imagen=imagen_url,
            idAdministrador=request.user # Asocia la máquina al administrador autenticado actualmente
        )
        
        # Redirige de regreso al catálogo general para ver la nueva máquina añadida
        return redirect('catalogo:gestion_maquinas')

    return render(request, 'catalogo/catalogo_form.html')
  
#-------------------------------
# VISTA DEL CATÁLOGO PARA EL CLIENTE
#-------------------------------
def catalogo_maquinas_view(request):
    # Obtenemos los datos reales de la base de datos para el cliente
    maquinas = Maquina.objects.all()
    
    context = {
        'maquinas': maquinas
    }
    # Renderizamos únicamente la vista del cliente con sus datos
    return render(request, 'catalogo/catalogo_maquinas.html', context)

#-------------------------------
# EDITAR MAQUINA
#-------------------------------
@login_required(login_url='usuarios:login')
def editar_maquina(request, pk):
    maquina = get_object_or_404(Maquina, pk=pk)
    
    if request.method == 'POST':
        maquina.nombre = request.POST.get('nombre')
        maquina.descripcion = request.POST.get('descripcion')
        maquina.instruccionesUso = request.POST.get('instruccionesUso')
        maquina.estadoDisponible = True if request.POST.get('estadoDisponible') == 'True' else False
        
        # Si marcaron la casilla de eliminar imagen
        if request.POST.get('eliminar_imagen'):
            maquina.imagen = ''
        
        # Si suben una nueva imagen
        elif request.FILES.get('imagen'):
            imagen_archivo = request.FILES['imagen']
            fs = FileSystemStorage()
            filename = fs.save(f"maquinas/{imagen_archivo.name}", imagen_archivo)
            maquina.imagen = fs.url(filename)
            
        maquina.save()
        return redirect('catalogo:gestion_maquinas')

    context = {
        'maquina': maquina
    }
    return render(request, 'catalogo/catalogo_editar.html', context)

#-------------------------------
# ELIMINAR MAQUINA
#-------------------------------
@login_required(login_url='usuarios:login')
def eliminar_maquina(request, pk):
    maquina = get_object_or_404(Maquina, pk=pk)
    if request.method == 'POST':
        password = request.POST.get('password')

        # Verificamos si la contraseña coincide con la del usuario administrador actual
        user = authenticate(username=request.user.username, password=password)
        
        if user is not None:
            maquina.delete()
            return redirect('catalogo:gestion_maquinas')
        else:
            # Si la contraseña es incorrecta
            return redirect('catalogo:gestion_maquinas')
            
    return redirect('catalogo:gestion_maquinas')

#-------------------------------
# AGREGAR AQUI EL CRUD
#-------------------------------

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def api_maquinas_lista_crear(request):
    if request.method == 'GET':
        maquinas = Maquina.objects.all()
        serializer = MaquinaSerializer(maquinas, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    if request.method == 'POST':
        serializer = MaquinaSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def api_maquina_detalle(request, id):
    """
    GET: Obtiene una máquina por su idMaquina.
    PUT / PATCH: Actualiza total o parcialmente una máquina.
    DELETE: Elimina una máquina por su idMaquina.
    """
    maquina = get_object_or_404(Maquina, idMaquina=id)

    if request.method == 'GET':
        serializer = MaquinaSerializer(maquina)
        return Response(serializer.data, status=status.HTTP_200_OK)

    if request.method in ['PUT', 'PATCH']:
        partial = (request.method == 'PATCH')
        serializer = MaquinaSerializer(maquina, data=request.data, partial=partial)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    if request.method == 'DELETE':
        maquina.delete()
        return Response(
            {'mensaje': 'Máquina eliminada correctamente.'},
            status=status.HTTP_204_NO_CONTENT
        )