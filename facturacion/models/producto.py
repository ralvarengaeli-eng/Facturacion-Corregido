from django.db import models


class Producto(models.Model):
    nombre = models.CharField(max_length=100)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    foto = models.ImageField(upload_to='productos/', blank=True, null=True)
    disponible_menu = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name='Disponible en menú web',
        help_text='Si está activo, el producto aparece en la página pública /pedir/',
    )

    def __str__(self):
        return self.nombre
