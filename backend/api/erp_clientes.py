"""Padrón de clientes del ERP (FASA) para la activación de cuentas.

`buscar_en_padron(numero)` consulta en solo lectura la tabla `clientes` de la
base configurada en `ERP_CLIENTES_DB_ALIAS` (por defecto `fasa`) y devuelve los
datos del cliente, o None si no existe. Si la base falla lanza
`PadronNoDisponible`: "no se pudo validar" nunca se confunde con "no existe".

`documento_coincide(ingresado, datos)` decide si el CUIT/DNI que escribió la
persona corresponde al cliente del padrón y `tiene_documento(datos)` si el
padrón tiene algún documento confiable para verificar identidad.

`normalizar_codigo` sigue viviendo acá porque la usa el login dual.
"""

import logging
import re
import secrets

from django.conf import settings
from django.db import connections

logger = logging.getLogger('api')

# Un CUIT repetido en muchísimos clientes (ej: consumidor final genérico) no
# sirve para probar identidad.
MAX_CLIENTES_POR_CUIT = 5

# Prefijos de CUIT que se corresponden con un DNI (persona física).
PREFIJOS_CUIT_DNI = frozenset({'20', '23', '24', '27'})

_LARGO_CODIGO = 5
_LARGO_ZONA = 1


class PadronNoDisponible(Exception):
    """No se pudo consultar el padrón (base caída, credenciales, tabla)."""


def normalizar_codigo(codigo):
    """'40' -> '00040'. Devuelve None si no es numérico."""
    numero = (codigo or '').strip()
    if not numero.isdigit():
        return None
    return numero.zfill(_LARGO_CODIGO)


def _padron_alias():
    return getattr(settings, 'ERP_CLIENTES_DB_ALIAS', 'fasa')


def _texto(valor):
    return str(valor).strip() if valor is not None else ''


def _digitos(valor):
    return re.sub(r'\D', '', str(valor or ''))


def _significativo(digitos):
    """Sin ceros a la izquierda; None si no sirve como documento.

    Descarta vacíos, menos de 7 dígitos significativos y todos iguales.
    """
    limpio = (digitos or '').lstrip('0')
    if len(limpio) < 7 or len(set(limpio)) == 1:
        return None
    return limpio


def _coincide(a, b):
    if not a or not b:
        return False
    return secrets.compare_digest(a, b)


def _cuit_partes(cuit):
    """(prefijo, 8 dígitos centrales) de un CUIT de 11 dígitos."""
    if len(cuit) != 11:
        return None, None
    return cuit[:2], cuit[2:10]


def _habilitado(inhabilita):
    """NULL o 0000-00-00 (en cualquier motor) significan habilitado."""
    valor = _texto(inhabilita)
    return not valor or valor.startswith('0000-00-00')


def buscar_en_padron(numero):
    """Devuelve los datos del cliente del padrón o None si no existe.

    Consulta parametrizada por ZONA y CLIENTE por separado (usa la clave).
    Lanza PadronNoDisponible ante cualquier falla de la base.
    """
    numero = normalizar_codigo(numero)
    if numero is None or len(numero) != _LARGO_CODIGO:
        return None
    zona = numero[:_LARGO_ZONA]
    cliente = numero[_LARGO_ZONA:]
    sql = (
        'SELECT NOMBRE, LISTA, LOC_COD, PAGO, REGIVA, percepcion, CUIT, DNI, '
        'DOMICILIO, CAST(INHABILITA AS CHAR) '
        'FROM clientes WHERE ZONA = %s AND CLIENTE = %s'
    )
    try:
        with connections[_padron_alias()].cursor() as cursor:
            cursor.execute(sql, [zona, cliente])
            fila = cursor.fetchone()
    except Exception as exc:
        logger.error('Padrón no disponible (%s)', type(exc).__name__)
        raise PadronNoDisponible() from exc
    if fila is None:
        return None
    (nombre, lista, loc_cod, pago, regiva, percepcion, cuit, dni,
     domicilio, inhabilita) = fila
    return {
        'numero_cliente': numero,
        'nombre': _texto(nombre),
        'lista': _texto(lista),
        'localidad': _texto(loc_cod),
        'pago': _texto(pago),
        'regiva': _texto(regiva),
        'percepcion': _texto(percepcion),
        'cuit': _texto(cuit),
        'dni': _texto(dni),
        'domicilio': _texto(domicilio),
        'habilitado': _habilitado(inhabilita),
    }


def documento_coincide(ingresado, datos, cuits_compartidos=()):
    """True si el CUIT/DNI ingresado corresponde a los documentos del padrón.

    Acepta DNI (7 u 8 dígitos) o CUIT (11). El cruce DNI/CUIT solo vale para
    CUIT de persona física (prefijos 20, 23, 24 y 27). Compara sin ceros a la
    izquierda y con `secrets.compare_digest`.

    `cuits_compartidos` son CUITs (solo dígitos) que el padrón repite en
    muchísimos clientes: no verifican identidad, ni directo ni cruzados con el
    DNI que contienen. El DNI propio del cliente sigue sirviendo.
    """
    datos = datos or {}
    compartidos = set(cuits_compartidos or ())
    ingresado_raw = _digitos(ingresado)
    if len(ingresado_raw) not in (7, 8, 11):
        return False
    if len(ingresado_raw) == 11 and ingresado_raw in compartidos:
        return False
    ingresado_sig = _significativo(ingresado_raw)
    if ingresado_sig is None:
        return False

    cuit = _digitos(datos.get('cuit'))
    dni = _digitos(datos.get('dni'))
    cuit_utilizable = cuit not in compartidos
    cuit_sig = _significativo(cuit) if cuit_utilizable else None
    dni_sig = _significativo(dni)

    if len(ingresado_raw) == 11:
        # Escribió un CUIT: contra CUIT o contra DNI (solo persona física).
        if _coincide(ingresado_sig, cuit_sig):
            return True
        prefijo, centro = _cuit_partes(ingresado_raw)
        if prefijo in PREFIJOS_CUIT_DNI and _coincide(_significativo(centro), dni_sig):
            return True
        return False

    # Escribió un DNI: contra DNI o contra el centro del CUIT de persona física.
    if _coincide(ingresado_sig, dni_sig):
        return True
    if not cuit_utilizable:
        return False
    prefijo, centro = _cuit_partes(cuit)
    if prefijo in PREFIJOS_CUIT_DNI and _coincide(ingresado_sig, _significativo(centro)):
        return True
    return False


def _cuit_compartido(cuit):
    """True si ese CUIT figura en más de MAX_CLIENTES_POR_CUIT clientes."""
    sql = (
        'SELECT COUNT(*) FROM clientes WHERE '
        "REPLACE(REPLACE(REPLACE(TRIM(CUIT), '-', ''), '.', ''), ' ', '') = %s"
    )
    try:
        with connections[_padron_alias()].cursor() as cursor:
            cursor.execute(sql, [cuit])
            total = cursor.fetchone()[0]
    except Exception as exc:
        logger.error('Padrón no disponible al contar CUIT (%s)', type(exc).__name__)
        raise PadronNoDisponible() from exc
    return total > MAX_CLIENTES_POR_CUIT


def tiene_documento(datos):
    """True si hay algún documento utilizable para verificar identidad.

    Un CUIT cargado en más de MAX_CLIENTES_POR_CUIT clientes no cuenta.
    """
    datos = datos or {}
    cuit = _digitos(datos.get('cuit'))
    if _significativo(cuit) is not None and not _cuit_compartido(cuit):
        return True
    return _significativo(_digitos(datos.get('dni'))) is not None
