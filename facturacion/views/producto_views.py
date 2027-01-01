from django.contrib import messages
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from ..models import Producto
from ..forms import ProductoForm


def _contexto_lista(request, form_modal=None, modal_activo=None, objeto_editar=None):
    """Construye el contexto de la lista de productos con KPIs y ordenamiento."""
    from decimal import Decimal
    from django.db.models import Avg, Min, Max, Count

    orden = request.GET.get('orden', 'nombre').strip()
    mapa_orden = {
        'nombre': 'nombre',
        'precio_asc': 'precio',
        'precio_desc': '-precio',
    }
    campo_orden = mapa_orden.get(orden, 'nombre')

    productos = Producto.objects.all().order_by(campo_orden)
    stats = Producto.objects.aggregate(
        total=Count('id'),
        promedio=Avg('precio'),
        minimo=Min('precio'),
        maximo=Max('precio'),
    )
    error_eliminar = None

    if request.GET.get('error') == 'no_se_puede_eliminar':
        error_eliminar = (
            f"No se puede eliminar \"{request.GET.get('nombre', '')}\": ya se vendió antes, "
            "y borrarlo perdería el detalle de esas ventas."
        )

    if modal_activo is None:
        abrir_modal = request.GET.get('abrir_modal', '').strip()
        if abrir_modal == 'crear':
            modal_activo = 'crear'
            form_modal = form_modal or ProductoForm()
        elif abrir_modal.startswith('editar_'):
            try:
                pk = int(abrir_modal.split('_', 1)[1])
                obj = Producto.objects.filter(pk=pk).first()
                if obj:
                    modal_activo = 'editar'
                    objeto_editar = obj
                    form_modal = form_modal or ProductoForm(instance=obj)
            except (ValueError, IndexError):
                pass

    total_en_menu = sum(1 for p in productos if p.disponible_menu)
    return {
        'productos': productos,
        'orden': orden,
        'total_productos': stats['total'] or 0,
        'total_en_menu': total_en_menu,
        'precio_promedio': stats['promedio'] or Decimal('0'),
        'precio_min': stats['minimo'] or Decimal('0'),
        'precio_max': stats['maximo'] or Decimal('0'),
        'error_eliminar': error_eliminar,
        'modal_activo': modal_activo,
        'form_modal': form_modal,
        'objeto_editar': objeto_editar,
    }


@login_required(login_url='login')
def producto_list(request):
    return render(request, 'facturacion/productos/producto_list.html',
                  _contexto_lista(request))


@login_required(login_url='login')
def producto_create(request):
    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES)
        origen = request.POST.get('origen', '').strip()
        es_ajax = origen in ('venta', 'modal_listado')

        if form.is_valid():
            producto = form.save()

            if origen == 'venta':
                return JsonResponse({
                    'ok': True,
                    'producto': {
                        'id': producto.id,
                        'nombre': producto.nombre,
                        'precio': float(producto.precio),
                        'foto_url': producto.foto.url if producto.foto else '',
                    }
                })

            if origen == 'modal_listado':
                return JsonResponse({'ok': True, 'producto_id': producto.id})

            messages.success(request, f'Producto "{producto.nombre}" creado correctamente.')
            return redirect('producto_list')

        # Form inválido
        if es_ajax:
            return JsonResponse({
                'ok': False,
                'errors': _form_errors_to_dict(form),
            }, status=400)

        messages.error(request, 'Revisá los errores del formulario.')
        return render(
            request,
            'facturacion/productos/producto_list.html',
            _contexto_lista(request, form_modal=form, modal_activo='crear'),
        )

    return redirect(f"{reverse('producto_list')}?abrir_modal=crear")


@login_required(login_url='login')
def producto_update(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES, instance=producto)
        origen = request.POST.get('origen', '').strip()
        es_ajax = origen == 'modal_listado'

        if form.is_valid():
            producto = form.save()

            if es_ajax:
                return JsonResponse({'ok': True, 'producto_id': producto.id})

            messages.success(request, f'Producto "{producto.nombre}" actualizado.')
            return redirect('producto_list')

        # Form inválido
        if es_ajax:
            return JsonResponse({
                'ok': False,
                'errors': _form_errors_to_dict(form),
            }, status=400)

        messages.error(request, 'Revisá los errores del formulario.')
        return render(
            request,
            'facturacion/productos/producto_list.html',
            _contexto_lista(request, form_modal=form, modal_activo='editar',
                            objeto_editar=producto),
        )

    return redirect(f"{reverse('producto_list')}?abrir_modal=editar_{pk}")


@login_required(login_url='login')
def producto_delete(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    if request.method == 'POST':
        try:
            nombre = producto.nombre
            producto.delete()
            messages.success(request, f'Producto "{nombre}" eliminado.')
        except ProtectedError:
            messages.error(
                request,
                f'No se puede eliminar "{producto.nombre}": ya se vendió antes.'
            )
            return redirect('producto_list')
    return redirect('producto_list')


def _form_errors_to_dict(form):
    """Convierte los errores del form a un dict {campo: [mensajes]}."""
    return {campo: [str(m) for m in errores] for campo, errores in form.errors.items()}


@login_required(login_url='login')
def producto_toggle_menu(request, pk):
    """Alterna si un producto aparece en el menú público /pedir/."""
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Método no permitido.'}, status=405)

    producto = get_object_or_404(Producto, pk=pk)
    producto.disponible_menu = not producto.disponible_menu
    producto.save(update_fields=['disponible_menu'])
    total_en_menu = Producto.objects.filter(disponible_menu=True).count()
    return JsonResponse({
        'ok': True,
        'id': producto.pk,
        'disponible_menu': producto.disponible_menu,
        'total_en_menu': total_en_menu,
    })