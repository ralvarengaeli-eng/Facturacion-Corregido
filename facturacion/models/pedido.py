from decimal import Decimal
from django.db import models
from .producto import Producto


class PedidoCocina(models.Model):
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('EN_PREPARACION', 'En preparación'),
        ('LISTO', 'Listo'),
        ('ENTREGADO', 'Entregado'),
    ]
    ORIGEN_CHOICES = [
        ('COCINA', 'Cocina / Interno'),
        ('WEB', 'Catálogo Web / WhatsApp'),
    ]

    mesa_o_cliente = models.CharField(
        max_length=100,
        help_text='Mesa, nombre del cliente o referencia del pedido',
    )
    nota = models.TextField(blank=True)
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='PENDIENTE',
    )
    origen = models.CharField(
        max_length=10,
        choices=ORIGEN_CHOICES,
        default='COCINA',
        db_index=True,
    )
    cliente = models.ForeignKey(
        'Cliente',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pedidos_cocina',
        help_text='Cliente vinculado automáticamente si coincide nombre/teléfono',
    )
    nombre_contacto = models.CharField(max_length=100, blank=True)
    local_contacto = models.CharField(max_length=100, blank=True)
    telefono_contacto = models.CharField(max_length=30, blank=True)
    venta_generada = models.ForeignKey(
        'Venta',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pedidos_origen',
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha']

    def __str__(self):
        return f"Pedido #{self.id} - {self.mesa_o_cliente}"

    @property
    def total_estimado(self):
        return sum(
            (item.cantidad * item.producto.precio for item in self.items.all()),
            Decimal('0.00'),
        )


class DetallePedido(models.Model):
    pedido = models.ForeignKey(
        PedidoCocina,
        on_delete=models.CASCADE,
        related_name='items',
    )
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(default=1)
    nota_item = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"{self.cantidad} x {self.producto}"
