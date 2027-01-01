from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()


def _a_entero_formateado(valor):
    if valor is None or valor == '':
        return '0'
    try:
        num = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        return str(valor)
    signo = '-' if num < 0 else ''
    entero = abs(int(round(num)))
    return f"{signo}{entero:,}".replace(',', '.')


@register.filter(name='miles')
def miles(valor):
    """Formatea un número con separador de miles usando punto (ej: 12500 -> 12.500)."""
    return _a_entero_formateado(valor)


@register.filter(name='gs')
def gs(valor):
    """Formatea un monto en guaraníes (ej: 12500 -> Gs. 12.500)."""
    return f"Gs. {_a_entero_formateado(valor)}"


@register.filter(name='wa_py')
def wa_py(telefono):
    """Normaliza un número de teléfono paraguayo para enlaces wa.me (ej: 0981 123 456 -> 595981123456)."""
    if not telefono:
        return ''
    digitos = ''.join(ch for ch in str(telefono) if ch.isdigit())
    if not digitos:
        return ''
    if digitos.startswith('595'):
        return digitos
    if digitos.startswith('0') and len(digitos) in (9, 10):
        return '595' + digitos[1:]
    if len(digitos) == 9 and digitos.startswith('9'):
        return '595' + digitos
    return digitos
