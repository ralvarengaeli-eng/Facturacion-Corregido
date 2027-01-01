from decimal import Decimal
from urllib.parse import quote
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum, Count, Q, F
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.paginator import Paginator
from ..models import Cliente, PagoDeuda, Venta, Caja, MovimientoCaja
from ..forms import ClienteForm, PagoDeudaForm
from ..services import aplicar_pago_fifo, registrar_movimiento_caja_pago


def _contexto_lista(request, form_modal=None, modal_activo=None, objeto_editar=None):
    """Optimizado: obtiene KPIs en una consulta y aplica buscador + paginación."""
    
    # --- BUSCADOR Y FILTROS ---
    buscar = request.GET.get('buscar', '').strip()
    solo_con_deuda = request.GET.get('solo_con_deuda', '') == '1'
    
    clientes_qs = Cliente.objects.all().order_by('nombre_local', 'nombre')
    
    if buscar:
        clientes_qs = clientes_qs.filter(
            Q(nombre__icontains=buscar) |
            Q(nombre_local__icontains=buscar) |
            Q(telefono__icontains=buscar)
        )
        
    if solo_con_deuda:
        clientes_qs = clientes_qs.filter(deuda__gt=0)

    # --- KPIs (se calculan sobre el queryset completo para filtrado instantáneo en cliente) ---
    clientes_lista = list(clientes_qs)
    clientes_con_deuda = sum(1 for c in clientes_lista if c.deuda > 0)
    monto_total_deuda = sum((c.deuda for c in clientes_lista if c.deuda > 0), Decimal('0.00'))

    # --- MANEJO DE ERRORES DE ELIMINACIÓN ---
    error_eliminar = None
    if request.GET.get('error') == 'no_se_puede_eliminar':
        error_eliminar = (
            f"No se puede eliminar a \"{request.GET.get('nombre', '')}\": ya tiene ventas "
            "registradas, y borrarlo perdería ese historial."
        )

    # --- LÓGICA DE MODALES ---
    if modal_activo is None:
        abrir_modal = request.GET.get('abrir_modal', '').strip()
        if abrir_modal == 'crear':
            modal_activo = 'crear'
            form_modal = form_modal or ClienteForm()
        elif abrir_modal.startswith('editar_'):
            try:
                pk = int(abrir_modal.split('_', 1)[1])
                obj = Cliente.objects.filter(pk=pk).first()
                if obj:
                    modal_activo = 'editar'
                    objeto_editar = obj
                    form_modal = form_modal or ClienteForm(instance=obj)
            except (ValueError, IndexError):
                pass

    return {
        'clientes': clientes_lista,
        'page_obj': None,
        'total_clientes': len(clientes_lista),
        'clientes_con_deuda': clientes_con_deuda,
        'monto_total_deuda': monto_total_deuda,
        'error_eliminar': error_eliminar,
        'modal_activo': modal_activo,
        'form_modal': form_modal,
        'objeto_editar': objeto_editar,
        'buscar': buscar,
        'solo_con_deuda': solo_con_deuda,
    }


@login_required(login_url='login')
def cliente_list(request):
    return render(request, 'facturacion/clientes/cliente_list.html',
                  _contexto_lista(request))


@login_required(login_url='login')
def cliente_create(request):
    if request.method == 'POST':
        form = ClienteForm(request.POST)
        origen = request.POST.get('origen', '').strip()
        es_ajax = origen in ('venta', 'modal_listado')
        confirmar_duplicado = request.POST.get('confirmar_duplicado', '') == '1'

        if form.is_valid():
            duplicado = form.cliente_duplicado() if not confirmar_duplicado else None

            if duplicado and es_ajax:
                return JsonResponse({
                    'ok': False,
                    'duplicado': True,
                    'mensaje': f'Ya existe un cliente "{duplicado.nombre} ({duplicado.nombre_local})". ¿Confirmás que es otro distinto?',
                }, status=409)

            if duplicado and not es_ajax:
                messages.warning(
                    request,
                    f'Ya existe un cliente con el mismo nombre y local: '
                    f'"{duplicado.nombre} ({duplicado.nombre_local})". '
                    f'Si estás seguro, presioná "Confirmar de todos modos".'
                )
                return render(
                    request,
                    'facturacion/clientes/cliente_list.html',
                    _contexto_lista(
                        request,
                        form_modal=form,
                        modal_activo='crear',
                    ),
                )

            cliente = form.save()

            if origen == 'venta':
                return JsonResponse({
                    'ok': True,
                    'cliente': {
                        'id': cliente.id,
                        'nombre': cliente.nombre,
                        'nombre_local': cliente.nombre_local or '',
                        'tipo_pago': cliente.tipo_pago or 'CONTADO',
                        'nombre_display': str(cliente),
                    }
                })

            if origen == 'modal_listado':
                return JsonResponse({'ok': True, 'cliente_id': cliente.id})

            messages.success(request, f'Cliente "{cliente.nombre}" creado.')
            return redirect('cliente_list')

        if es_ajax:
            return JsonResponse({
                'ok': False,
                'errors': _form_errors_to_dict(form),
            }, status=400)

        messages.error(request, 'Revisá los errores del formulario.')
    else:
        form = ClienteForm()
    return render(request, 'facturacion/clientes/cliente_form.html', {'form': form})


@login_required(login_url='login')
def cliente_update(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    if request.method == 'POST':
        form = ClienteForm(request.POST, instance=cliente)
        origen = request.POST.get('origen', '').strip()
        es_ajax = origen == 'modal_listado'
        confirmar_duplicado = request.POST.get('confirmar_duplicado', '') == '1'

        if form.is_valid():
            duplicado = form.cliente_duplicado() if not confirmar_duplicado else None

            if duplicado and es_ajax:
                return JsonResponse({
                    'ok': False,
                    'duplicado': True,
                    'mensaje': f'Ya existe otro cliente "{duplicado.nombre} ({duplicado.nombre_local})". ¿Confirmás que no es un duplicado?',
                }, status=409)

            if duplicado and not es_ajax:
                messages.warning(
                    request,
                    f'Ya existe un cliente con el mismo nombre y local: '
                    f'"{duplicado.nombre} ({duplicado.nombre_local})". '
                    f'Si estás seguro, presioná "Guardar de todos modos".'
                )
                return render(
                    request,
                    'facturacion/clientes/cliente_list.html',
                    _contexto_lista(
                        request,
                        form_modal=form,
                        modal_activo='editar',
                        objeto_editar=cliente,
                    ),
                )

            cliente = form.save()

            if es_ajax:
                return JsonResponse({'ok': True, 'cliente_id': cliente.id})

            messages.success(request, f'Cliente "{cliente.nombre}" actualizado.')
            return redirect('cliente_list')

        if es_ajax:
            return JsonResponse({
                'ok': False,
                'errors': _form_errors_to_dict(form),
            }, status=400)

        messages.error(request, 'Revisá los errores del formulario.')
    else:
        form = ClienteForm(instance=cliente)
    return render(request, 'facturacion/clientes/cliente_form.html', {
        'form': form,
        'object': cliente,
    })


@login_required(login_url='login')
def cliente_delete(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    if request.method == 'POST':
        try:
            nombre = cliente.nombre
            cliente.delete()
            messages.success(request, f'Cliente "{nombre}" eliminado.')
        except ProtectedError:
            messages.error(
                request,
                f'No se puede eliminar a "{cliente.nombre}": tiene ventas registradas.'
            )
            return redirect(
                f"{reverse('cliente_list')}?error=no_se_puede_eliminar&nombre={quote(cliente.nombre)}"
            )
    return redirect('cliente_list')


def _fmt_gs(valor):
    return f"Gs. {round(Decimal(str(valor or 0))):,}".replace(',', '.')


def _serializar_historial_pagos(cliente, es_superuser=False, limite=30):
    pagos = (
        cliente.pagos
        .select_related('venta', 'registrado_por')
        .prefetch_related('venta__detalles__producto', 'venta__items_manuales')
        .order_by('-fecha')[:limite]
    )
    resultado = []
    for p in pagos:
        venta_info = None
        if p.venta:
            items = [f"{d.cantidad}x {d.producto.nombre}" for d in p.venta.detalles.all()]
            items += [f"1x {m.descripcion}" for m in p.venta.items_manuales.all()]
            venta_info = {
                'id': p.venta.id,
                'fecha': timezone.localtime(p.venta.fecha).strftime('%d/%m/%Y %H:%M'),
                'total': float(p.venta.total),
                'total_fmt': _fmt_gs(p.venta.total),
                'productos': ', '.join(items) if items else 'Sin ítems',
            }
        resultado.append({
            'id': p.id,
            'fecha': timezone.localtime(p.fecha).strftime('%d/%m/%Y %H:%M'),
            'monto': float(p.monto),
            'monto_fmt': _fmt_gs(p.monto),
            'forma_pago': p.forma_pago,
            'forma_pago_display': p.get_forma_pago_display(),
            'registrado_por': p.registrado_por.get_username() if p.registrado_por else '-',
            'observacion': p.observacion or '',
            'venta': venta_info,
            'puede_anular': es_superuser,
        })
    return resultado


@login_required(login_url='login')
def pagar_deuda_datos_api(request, cliente_id):
    """Devuelve datos del cliente y su historial de pagos con detalle de ventas."""
    cliente = get_object_or_404(Cliente, pk=cliente_id)
    historial = _serializar_historial_pagos(cliente, es_superuser=request.user.is_superuser)
    return JsonResponse({
        'ok': True,
        'cliente': {
            'id': cliente.id,
            'nombre': cliente.nombre,
            'nombre_local': cliente.nombre_local or '',
            'telefono': cliente.telefono or '',
            'tipo_pago': cliente.tipo_pago or 'CONTADO',
            'deuda': float(cliente.deuda),
            'deuda_fmt': _fmt_gs(cliente.deuda),
        },
        'historial': historial,
    })


@login_required(login_url='login')
def pagar_deuda(request, cliente_id):
    cliente = get_object_or_404(Cliente, pk=cliente_id)
    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    next_url = request.GET.get('next') or request.POST.get('next') or ''
    if next_url and not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = ''

    if request.method == 'POST':
        form = PagoDeudaForm(request.POST, cliente=cliente)
        if form.is_valid():
            monto_pago = form.cleaned_data['monto']
            forma_pago = request.POST.get('forma_pago', 'EFECTIVO').upper()
            if forma_pago not in ('EFECTIVO', 'TRANSFERENCIA'):
                forma_pago = 'EFECTIVO'

            if monto_pago > cliente.deuda and cliente.tipo_pago != 'CREDITO':
                msg = (
                    f'El monto ({_fmt_gs(monto_pago)}) supera la deuda actual '
                    f'({_fmt_gs(cliente.deuda)}). Solo los clientes con '
                    f'preferencia "Crédito" pueden tener saldo a favor.'
                )
                if es_ajax:
                    return JsonResponse({'ok': False, 'error': msg}, status=400)
                messages.error(request, msg)
                historial_pagos = (
                    cliente.pagos
                    .select_related('venta', 'registrado_por')
                    .prefetch_related('venta__detalles__producto', 'venta__items_manuales')
                    .order_by('-fecha')
                )
                return render(
                    request,
                    'facturacion/clientes/cliente_pagar_deuda.html',
                    {
                        'cliente': cliente,
                        'form': form,
                        'historial_pagos': historial_pagos,
                        'next': next_url,
                    },
                )

            deuda_anterior = cliente.deuda
            with transaction.atomic():
                pagos_creados = aplicar_pago_fifo(
                    cliente, monto_pago, request.user, forma_pago,
                )

                Cliente.objects.filter(pk=cliente.pk).update(deuda=F('deuda') - monto_pago)
                cliente.refresh_from_db(fields=['deuda'])

                registrar_movimiento_caja_pago(
                    cliente, monto_pago, forma_pago, request.user, pagos_creados
                )

            if es_ajax:
                # Detalle FIFO de pagos aplicados
                pagos_ids = [p.id for p in pagos_creados]
                pagos_detallados = (
                    PagoDeuda.objects.filter(id__in=pagos_ids)
                    .select_related('venta')
                    .prefetch_related('venta__detalles__producto', 'venta__items_manuales')
                    .order_by('id')
                )
                aplicaciones = []
                for p in pagos_detallados:
                    if p.venta:
                        items = [f"{d.cantidad}x {d.producto.nombre}" for d in p.venta.detalles.all()]
                        items += [f"1x {m.descripcion}" for m in p.venta.items_manuales.all()]
                        aplicaciones.append({
                            'tipo': 'venta',
                            'venta_id': p.venta.id,
                            'venta_fecha': timezone.localtime(p.venta.fecha).strftime('%d/%m/%Y %H:%M'),
                            'productos': ', '.join(items) if items else 'Sin ítems',
                            'monto_fmt': _fmt_gs(p.monto),
                            'observacion': '',
                        })
                    else:
                        aplicaciones.append({
                            'tipo': 'saldo_favor',
                            'venta_id': None,
                            'venta_fecha': '',
                            'productos': '',
                            'monto_fmt': _fmt_gs(p.monto),
                            'observacion': p.observacion or 'Saldo a favor',
                        })

                return JsonResponse({
                    'ok': True,
                    'mensaje': f'Pago de {_fmt_gs(monto_pago)} registrado para {cliente.nombre}.',
                    'pago': {
                        'monto': float(monto_pago),
                        'monto_fmt': _fmt_gs(monto_pago),
                        'forma_pago': forma_pago,
                        'forma_pago_display': dict(PagoDeuda.FORMA_PAGO_CHOICES).get(forma_pago, forma_pago),
                        'fecha': timezone.localtime().strftime('%d/%m/%Y %H:%M'),
                        'registrado_por': request.user.get_username(),
                        'deuda_anterior_fmt': _fmt_gs(deuda_anterior),
                        'deuda_nueva': float(cliente.deuda),
                        'deuda_nueva_fmt': _fmt_gs(cliente.deuda),
                        'aplicaciones': aplicaciones,
                    },
                    'cliente': {
                        'id': cliente.id,
                        'nombre': cliente.nombre,
                        'nombre_local': cliente.nombre_local or '',
                        'telefono': cliente.telefono or '',
                        'deuda': float(cliente.deuda),
                        'deuda_fmt': _fmt_gs(cliente.deuda),
                    },
                    'historial': _serializar_historial_pagos(cliente, es_superuser=request.user.is_superuser),
                })

            messages.success(
                request,
                f'Pago de {_fmt_gs(monto_pago)} registrado para {cliente.nombre}.'
            )

            if next_url:
                return redirect(next_url)
            return redirect('informes_deudas')
        elif es_ajax:
            errores = []
            for lista in form.errors.values():
                errores.extend([str(e) for e in lista])
            return JsonResponse({
                'ok': False,
                'error': ' '.join(errores) or 'Ingresá un monto válido.',
            }, status=400)
    else:
        form = PagoDeudaForm(cliente=cliente)

    historial_pagos = (
        cliente.pagos
        .select_related('venta', 'registrado_por')
        .prefetch_related('venta__detalles__producto', 'venta__items_manuales')
        .order_by('-fecha')
    )
    return render(request, 'facturacion/clientes/cliente_pagar_deuda.html', {
        'cliente': cliente,
        'form': form,
        'historial_pagos': historial_pagos,
        'next': next_url,
    })


@login_required(login_url='login')
def anular_pago(request, pago_id):
    """Anula un pago de deuda individual (solo superusuarios, POST).
    Restaura la deuda del cliente, marca como anulado el MovimientoCaja vinculado
    y elimina el registro PagoDeuda."""
    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    pago = get_object_or_404(PagoDeuda.objects.select_related('cliente'), pk=pago_id)
    cliente = pago.cliente

    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if next_url and not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = ''

    redirect_url = reverse('pagar_deuda', args=[cliente.id])
    if next_url:
        redirect_url = f"{redirect_url}?next={quote(next_url)}"

    if not request.user.is_superuser:
        msg = 'Solo un administrador puede anular pagos registrados.'
        if es_ajax:
            return JsonResponse({'ok': False, 'error': msg}, status=403)
        messages.error(request, msg)
        return redirect(redirect_url)

    if request.method != 'POST':
        if es_ajax:
            return JsonResponse({'ok': False, 'error': 'Método no permitido.'}, status=405)
        return redirect(redirect_url)

    monto = pago.monto
    with transaction.atomic():
        MovimientoCaja.objects.filter(
            pago_deuda=pago, anulado=False
        ).update(
            anulado=True,
            fecha_anulacion=timezone.now(),
        )
        Cliente.objects.filter(pk=cliente.pk).update(deuda=F('deuda') + monto)
        pago.delete()
        cliente.refresh_from_db(fields=['deuda'])

    msg = f'Pago de {_fmt_gs(monto)} anulado. Se restauró la deuda de {cliente.nombre}.'
    if es_ajax:
        return JsonResponse({
            'ok': True,
            'mensaje': msg,
            'cliente': {
                'id': cliente.id,
                'deuda': float(cliente.deuda),
                'deuda_fmt': _fmt_gs(cliente.deuda),
            },
            'historial': _serializar_historial_pagos(cliente, es_superuser=request.user.is_superuser),
        })

    messages.success(request, msg)
    return redirect(redirect_url)


@login_required(login_url='login')
def cliente_perfil(request, cliente_id):
    """Perfil completo del cliente con todas sus compras, pagos y KPIs."""
    cliente = get_object_or_404(Cliente, pk=cliente_id)

    ventas = list(
        Venta.objects
        .filter(cliente=cliente)
        .prefetch_related('detalles__producto', 'items_manuales', 'pagos')
        .order_by('-fecha')
    )
    pagos = list(
        cliente.pagos
        .select_related('venta', 'registrado_por')
        .prefetch_related('venta__detalles__producto', 'venta__items_manuales')
        .order_by('-fecha')
    )

    ventas_vigentes = [v for v in ventas if not v.anulada]
    total_comprado = sum((v.total for v in ventas_vigentes), Decimal('0.00'))
    total_pagado = sum((p.monto for p in pagos), Decimal('0.00'))

    # Enriquecer cada venta con ítems estructurados para mostrar tipo ticket legible
    ventas_con_detalle = []
    for v in ventas:
        items_lista = [
            {
                'cantidad': d.cantidad,
                'nombre': d.producto.nombre,
                'manual': False,
                'subtotal': d.cantidad * d.precio_unitario,
            }
            for d in v.detalles.all()
        ]
        items_lista += [
            {
                'cantidad': 1,
                'nombre': m.descripcion,
                'manual': True,
                'subtotal': m.precio,
            }
            for m in v.items_manuales.all()
        ]
        total_unidades = sum(it['cantidad'] for it in items_lista)
        pagado_venta = sum((p.monto for p in v.pagos.all()), Decimal('0.00'))
        ventas_con_detalle.append({
            'venta': v,
            'items': items_lista,
            'total_unidades': total_unidades,
            'pagado': pagado_venta,
            'saldo': max(Decimal('0.00'), v.total - pagado_venta) if v.forma_pago == 'CREDITO' and not v.anulada else Decimal('0.00'),
        })

    return render(request, 'facturacion/clientes/cliente_perfil.html', {
        'cliente': cliente,
        'ventas_detalle': ventas_con_detalle,
        'pagos': pagos,
        'cantidad_compras': len(ventas_vigentes),
        'cantidad_anuladas': len(ventas) - len(ventas_vigentes),
        'total_comprado': total_comprado,
        'total_pagado': total_pagado,
    })


@login_required(login_url='login')
def cliente_historial_ventas_api(request, cliente_id):
    """Devuelve el historial de ventas del cliente en JSON para el modal."""
    cliente = get_object_or_404(Cliente, pk=cliente_id)
    
    ventas = Venta.objects.filter(cliente=cliente).prefetch_related(
        'detalles__producto', 'items_manuales'
    ).order_by('-fecha')
    
    data = []
    for v in ventas:
        # Armar el resumen de productos de esta venta
        productos = []
        for d in v.detalles.all():
            productos.append(f"{d.cantidad}x {d.producto.nombre}")
        for m in v.items_manuales.all():
            productos.append(f"1x {m.descripcion} (manual)")
            
        productos_str = ", ".join(productos) if productos else "(sin ítems)"
        
        data.append({
            'id': v.id,
            'fecha': timezone.localtime(v.fecha).strftime('%d/%m/%Y %H:%M'),
            'forma_pago': v.get_forma_pago_display(),
            'estado': v.get_estado_display(),
            'estado_raw': v.estado,
            'total': float(v.total),
            'total_fmt': f'{v.total:,.0f}',
            'anulada': v.anulada,
            'productos': productos_str,
        })
        
    return JsonResponse({
        'ok': True,
        'cliente': {
            'nombre': cliente.nombre,
            'nombre_local': cliente.nombre_local,
            'deuda_fmt': f'{cliente.deuda:,.0f}'
        },
        'ventas': data
    })


def _form_errors_to_dict(form):
    """Convierte los errores del form a un dict {campo: [mensajes]}."""
    return {campo: [str(m) for m in errores] for campo, errores in form.errors.items()}