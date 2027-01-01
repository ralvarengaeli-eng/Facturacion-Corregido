from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('facturacion', '0015_pagodeuda_forma_pago_alter_registroauditoria_accion_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='producto',
            name='disponible_menu',
            field=models.BooleanField(
                db_index=True,
                default=False,
                help_text='Si está activo, el producto aparece en la página pública /pedir/',
                verbose_name='Disponible en menú web',
            ),
        ),
        migrations.AddField(
            model_name='pedidococina',
            name='cliente',
            field=models.ForeignKey(
                blank=True,
                help_text='Cliente vinculado automáticamente si coincide nombre/teléfono',
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='pedidos_cocina',
                to='facturacion.cliente',
            ),
        ),
        migrations.AddField(
            model_name='pedidococina',
            name='local_contacto',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='pedidococina',
            name='nombre_contacto',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='pedidococina',
            name='origen',
            field=models.CharField(
                choices=[('COCINA', 'Cocina / Interno'), ('WEB', 'Catálogo Web / WhatsApp')],
                db_index=True,
                default='COCINA',
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='pedidococina',
            name='telefono_contacto',
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name='pedidococina',
            name='venta_generada',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='pedidos_origen',
                to='facturacion.venta',
            ),
        ),
    ]
