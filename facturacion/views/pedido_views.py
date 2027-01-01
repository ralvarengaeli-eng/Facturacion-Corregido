from decimal import Decimal
from urllib.parse import quote
from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from ..models import (
    Producto, Cliente, PedidoCocina, DetallePedido,
    Venta, DetalleVenta, Caja, MovimientoCaja,
)

WHATSAPP_NEGOCIO = '595985249735'


def _solo_digitos(texto):
    return ''.join(ch for ch in str(texto or '') if ch.isdigit())


def _buscar_cliente_coincidente(nombre, local, telefono):
    """Intenta encontrar un Cliente existente por teléfono (últimos 8-9 dígitos)
    o por coincidencia exacta de nombre y local (insensible a mayúsculas)."""
    tel_digitos = _solo_digitos(telefono)
    if len(tel_digitos) >= 8:
        sufijo = tel_digitos[-9:] if len(tel_digitos) >= 9 else tel_digitos[-8:]
        for c in Cliente.objects.exclude(telefono__isnull=True).exclude(telefono=''):
            c_dig = _solo_digitos(c.telefono)
            if len(c_dig) >= 8 and (c_dig.endswith(sufijo) or sufijo.endswith(c_dig[-8:])):
                return c

    nom = (nombre or '').strip().lower()
    loc = (local or '').strip().lower()
    if nom and loc:
        exacto = Cliente.objects.filter(
            nombre__iexact=nom,
            nombre_local__iexact=loc,
        ).first()
        if exacto:
            return exacto
    elif nom:
        exactos = list(Cliente.objects.filter(nombre__iexact=nom)[:2])
        if len(exactos) == 1:
            return exactos[0]

    return None


@login_required(login_url='login')
def pedido_create(request):
    error = None

    if request.method == 'POST':
        mesa_o_cliente = request.POST.get('mesa_o_cliente', '').strip()
        nota = request.POST.get('nota', '').strip()
        productos_ids = request.POST.getlist('producto_id[]')
        cantidades = request.POST.getlist('cantidad[]')
        notas_item = request.POST.getlist('nota_item[]')

        if not mesa_o_cliente:
            error = 'Indicá una mesa, nombre o referencia para el pedido.'
        elif not productos_ids:
            error = 'Agregá al menos un producto al pedido.'

        if not error:
            try:
                with transaction.atomic():
                    pedido = PedidoCocina.objects.create(
                        mesa_o_cliente=mesa_o_cliente,
                        nota=nota,
                        origen='COCINA',
                    )
                    productos_map = Producto.objects.in_bulk([
                        int(pid) for pid in productos_ids if str(pid).isdigit()
                    ])
                    for i, (prod_id, cantidad_str) in enumerate(zip(productos_ids, cantidades)):
                        cantidad = int(cantidad_str)
                        if cantidad < 1:
                            raise ValueError('Cantidad inválida')
                        producto = productos_map.get(int(prod_id))
                        if producto is None:
                            raise Producto.DoesNotExist(f'Producto {prod_id} no encontrado')
                        DetallePedido.objects.create(
                            pedido=pedido,
                            producto=producto,
                            cantidad=cantidad,
                            nota_item=notas_item[i] if i < len(notas_item) else '',
                        )
            except (ValueError, Producto.DoesNotExist):
                error = 'Hubo un problema con los productos del pedido. Verificá e intentá de nuevo.'
            else:
                messages.success(
                    request,
                    f'Pedido para "{mesa_o_cliente}" enviado a cocina.'
                )
                return redirect('pedido_list')

    productos = Producto.objects.all().order_by('nombre')
    context = {'productos': productos}
    if error:
        context['error'] = error
        messages.error(request, error)
    return render(request, 'facturacion/pedidos/pedido_form.html', context)


def pedir_publico(request):
    """Página pública /pedir/ (sin login) para clientes de WhatsApp.
    Muestra SOLO los productos marcados con disponible_menu=True.
    No factura ni genera deuda automáticamente: queda pendiente de confirmar en Pedidos."""
    productos = list(Producto.objects.filter(disponible_menu=True).order_by('nombre'))
    error = None

    if request.method == 'POST':
        # Honeypot anti-bots
        if request.POST.get('website', '').strip():
            return redirect('pedir_publico')

        nombre = request.POST.get('nombre', '').strip()[:100]
        local = request.POST.get('local', '').strip()[:100]
        telefono = request.POST.get('telefono', '').strip()[:30]
        nota = request.POST.get('nota', '').strip()[:400]

        productos_ids = request.POST.getlist('producto_id[]')
        cantidades = request.POST.getlist('cantidad[]')

        items_seleccionados = []
        prod_map = {p.id: p for p in productos}
        for pid_str, cant_str in zip(productos_ids, cantidades):
            if not str(pid_str).isdigit():
                continue
            try:
                cant = int(cant_str)
            except (TypeError, ValueError):
                continue
            if cant <= 0:
                continue
            cant = min(cant, 50)
            prod = prod_map.get(int(pid_str))
            if prod:
                items_seleccionados.append((prod, cant))

        if not nombre:
            error = 'Por favor escribí tu nombre.'
        elif not local:
            error = 'Por favor indicá tu local o lugar de entrega.'
        elif len(_solo_digitos(telefono)) < 7:
            error = 'Por favor escribí un número de teléfono válido.'
        elif not items_seleccionados:
            error = 'Elegí al menos un producto del menú.'

        if not error:
            cliente_match = _buscar_cliente_coincidente(nombre, local, telefono)
            mesa_ref = f"{nombre} ({local})"[:100]

            with transaction.atomic():
                pedido = PedidoCocina.objects.create(
                    mesa_o_cliente=mesa_ref,
                    nota=nota,
                    origen='WEB',
                    cliente=cliente_match,
                    nombre_contacto=nombre,
                    local_contacto=local,
                    telefono_contacto=telefono,
                )
                for prod, cant in items_seleccionados:
                    DetallePedido.objects.create(
                        pedido=pedido,
                        producto=prod,
                        cantidad=cant,
                    )

            total = sum((p.precio * c for p, c in items_seleccionados), Decimal('0.00'))
            total_fmt = f"Gs. {round(total):,}".replace(',', '.')
            lineas = [
                f"Hola! Acabo de hacer el *Pedido #{pedido.id}* en Comedor A.R.M.:",
                f"*Cliente:* {nombre} ({local})",
                f"*Tel:* {telefono}",
                "",
            ]
            for prod, cant in items_seleccionados:
                sub = f"Gs. {round(prod.precio * cant):,}".replace(',', '.')
                lineas.append(f"• {cant}× {prod.nombre} ({sub})")
            lineas.append("")
            lineas.append(f"*Total estimado:* {total_fmt}")
            if nota:
                lineas.append(f"*Nota:* {nota}")

            wa_url = f"https://wa.me/{WHATSAPP_NEGOCIO}?text={quote(chr(10).join(lineas))}"

            return render(request, 'facturacion/pedidos/pedir_exito.html', {
                'pedido': pedido,
                'items': [{'producto': p, 'cantidad': c, 'subtotal': p.precio * c} for p, c in items_seleccionados],
                'total': total,
                'wa_url': wa_url,
                'cliente_match': cliente_match,
            })

    return render(request, 'facturacion/pedidos/pedir_publico.html', {
        'productos': productos,
        'error': error,
        'form_data': request.POST if error else {},
    })


@login_required(login_url='login')
def pedido_list(request):
    pedidos = (
        PedidoCocina.objects
        .select_related('cliente', 'venta_generada')
        .prefetch_related('items__producto')
        .exclude(estado='ENTREGADO')
    )
    clientes = Cliente.objects.all().order_by('nombre_local', 'nombre')
    return render(request, 'facturacion/pedidos/pedido_list.html', {
        'pedidos': pedidos,
        'clientes': clientes,
    })


@login_required(login_url='login')
def pedido_actualizar_estado(request, pk, nuevo_estado):
    pedido = get_object_or_404(PedidoCocina, pk=pk)
    estados_validos = dict(PedidoCocina.ESTADO_CHOICES)
    if request.method == 'POST' and nuevo_estado in estados_validos:
        pedido.estado = nuevo_estado
        pedido.save(update_fields=['estado'])
        messages.success(
            request,
            f'Pedido #{pedido.id} → {pedido.get_estado_display()}.'
        )
    return redirect('pedido_list')


@login_required(login_url='login')
def pedido_confirmar_venta(request, pk):
    """Convierte un pedido (ej. recibido desde /pedir/) en una Venta real
    (Crédito/Deuda, Efectivo o Transferencia) recién cuando el dueño lo aprueba."""
    pedido = get_object_or_404(
        PedidoCocina.objects.select_related('cliente', 'venta_generada').prefetch_related('items__producto'),
        pk=pk,
    )
    if request.method != 'POST':
        return redirect('pedido_list')

    if pedido.venta_generada_id:
        messages.warning(request, f'El pedido #{pedido.id} ya fue confirmado como venta #{pedido.venta_generada_id}.')
        return redirect('pedido_list')

    items = list(pedido.items.all())
    if not items:
        messages.error(request, 'Este pedido no tiene productos para facturar.')
        return redirect('pedido_list')

    forma_pago = request.POST.get('forma_pago', 'EFECTIVO').upper()
    if forma_pago not in ('EFECTIVO', 'CREDITO', 'TRANSFERENCIA'):
        forma_pago = 'EFECTIVO'

    cliente_id = request.POST.get('cliente_id', '').strip()
    if cliente_id and cliente_id.isdigit():
        cliente = get_object_or_404(Cliente, pk=int(cliente_id))
    elif pedido.cliente_id:
        cliente = pedido.cliente
    else:
        cliente = Cliente.objects.filter(nombre__iexact='Consumidor Final').first()

    if not cliente:
        messages.error(request, 'Seleccioná un cliente antes de confirmar la venta.')
        return redirect('pedido_list')

    if forma_pago == 'CREDITO' and cliente.nombre.strip().lower() == 'consumidor final':
        messages.error(request, 'Para registrar como deuda/crédito tenés que seleccionar un cliente específico.')
        return redirect('pedido_list')

    total = sum((it.cantidad * it.producto.precio for it in items), Decimal('0.00'))
    estado_venta = 'PENDIENTE' if forma_pago == 'TRANSFERENCIA' else 'CONFIRMADA'

    with transaction.atomic():
        venta = Venta.objects.create(
            cliente=cliente,
            total=total,
            forma_pago=forma_pago,
            estado=estado_venta,
            confirmado_por=request.user if estado_venta == 'CONFIRMADA' else None,
            fecha_confirmacion=timezone.now() if estado_venta == 'CONFIRMADA' else None,
        )
        for it in items:
            DetalleVenta.objects.create(
                venta=venta,
                producto=it.producto,
                cantidad=it.cantidad,
                precio_unitario=it.producto.precio,
            )

        if forma_pago == 'CREDITO':
            Cliente.objects.filter(pk=cliente.pk).update(deuda=F('deuda') + total)
        elif forma_pago == 'EFECTIVO':
            caja = Caja.caja_abierta()
            if caja:
                MovimientoCaja.objects.create(
                    caja=caja,
                    tipo='VENTA',
                    forma_pago='EFECTIVO',
                    monto=total,
                    descripcion=f'Venta #{venta.id} (Pedido web #{pedido.id}) - {cliente.nombre}',
                    usuario=request.user,
                    venta=venta,
                )
        elif forma_pago == 'TRANSFERENCIA':
            caja = Caja.caja_abierta()
            if caja:
                MovimientoCaja.objects.create(
                    caja=caja,
                    tipo='VENTA',
                    forma_pago='TRANSFERENCIA',
                    monto=total,
                    descripcion=f'Venta #{venta.id} (Pedido web #{pedido.id}) - {cliente.nombre} (transf. pendiente)',
                    usuario=request.user,
                    venta=venta,
                )

        pedido.cliente = cliente
        pedido.venta_generada = venta
        pedido.estado = 'ENTREGADO'
        pedido.save(update_fields=['cliente', 'venta_generada', 'estado'])

    messages.success(
        request,
        f'Pedido #{pedido.id} confirmado como Venta #{venta.id} ({venta.get_forma_pago_display()}) para {cliente.nombre}.'
    )
    return redirect('pedido_list')
