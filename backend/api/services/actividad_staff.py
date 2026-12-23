"""Actividad de un cliente para el panel de staff.

Une las seis fuentes que registra el portal (ingresos, búsquedas, productos
abiertos, listas vistas, consultas de precio y descargas) en una sola lista
ordenada por fecha descendente, con paginado por cursor.

No depende de ``request``: la vista arma los parámetros y este módulo devuelve
la página. El cursor es opaco para el llamador: ``siguiente`` se pasa tal cual
en ``antes_de``. También se acepta una fecha y hora ISO como ``antes_de``
(devuelve lo estrictamente anterior).
"""

import re
from datetime import date, datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from ..models import (
    ArticuloVista,
    Busqueda,
    ConsultaPrecio,
    ExportEvent,
    ProductoAbierto,
    RegistroSesion,
)

LIMITE_MAXIMO = 100
LIMITE_POR_DEFECTO = 30

# Orden fijo entre fuentes cuando dos eventos tienen la misma fecha y hora.
_RANGO = {
    'descarga': 6,
    'consulta': 5,
    'vista': 4,
    'producto': 3,
    'busqueda': 2,
    'ingreso': 1,
}

_TIPOS_VALIDOS = {
    'ingreso', 'ingresos',
    'visto', 'vista', 'vistas',
    'busqueda', 'busquedas',
    'producto', 'productos', 'producto_abierto',
    'ofertas', 'discontinuados',
    'consulta', 'consultas', 'consulta_precio',
    'descarga', 'descargas', 'export',
    'todo', 'todos',
}


class EventosActividad(list):
    """Página de eventos. ``siguiente`` es el cursor para la próxima página."""

    siguiente = None


class _Cursor:
    __slots__ = ('fecha_hora', 'rango', 'pk')

    def __init__(self, fecha_hora, rango=None, pk=None):
        self.fecha_hora = fecha_hora
        self.rango = rango
        self.pk = pk


_CURSOR_RE = re.compile(r'^(?P<fecha>.+)\|(?P<rango>\d+)\|(?P<pk>\d+)$')

_MOVIL = (
    'mobile', 'android', 'iphone', 'ipad', 'ipod', 'windows phone', 'blackberry',
    'opera mini', 'iemobile', 'tablet', 'phone', 'silk', 'kindle', 'whatsapp',
    'fb_iab', 'fban', 'fbav', 'instagram', 'line/', 'micromessenger', 'wv',
)


def _aware(valor):
    if timezone.is_naive(valor):
        return timezone.make_aware(valor, timezone.get_current_timezone())
    return valor


def _parsear_fecha_hora(valor):
    if isinstance(valor, datetime):
        return _aware(valor)
    if isinstance(valor, date):
        return _aware(datetime.combine(valor, time.min))
    texto = str(valor or '').strip()
    if not texto:
        return None
    fecha = parse_date(texto)
    if fecha is not None:
        return _aware(datetime.combine(fecha, time.min))
    momento = parse_datetime(texto)
    if momento is None:
        return None
    return _aware(momento)


def _limite_dia(valor, fin=False):
    """Inicio (o fin) del día en hora de Argentina para ``desde``/``hasta``."""
    momento = _parsear_fecha_hora(valor)
    if momento is None:
        return None
    if isinstance(valor, datetime):
        return momento
    texto = str(valor or '').strip()
    if parse_datetime(texto) is not None and parse_date(texto) is None:
        return momento
    if fin:
        return momento + timedelta(days=1) - timedelta(microseconds=1)
    return momento


def _parsear_antes_de(valor):
    if valor is None or str(valor).strip() == '':
        return None
    texto = str(valor).strip()
    coincidencia = _CURSOR_RE.match(texto)
    if coincidencia:
        momento = _parsear_fecha_hora(coincidencia.group('fecha'))
        if momento is None:
            raise ValueError('El cursor de antes_de no es válido.')
        return _Cursor(momento, int(coincidencia.group('rango')), int(coincidencia.group('pk')))
    momento = _parsear_fecha_hora(texto)
    if momento is None:
        raise ValueError('antes_de debe ser una fecha y hora o un cursor válido.')
    return _Cursor(momento)


def _cursor_valor(fecha_hora, rango, pk):
    return f'{fecha_hora.isoformat()}|{rango}|{pk}'


def _normalizar_tipos(tipos):
    if not tipos:
        return set()
    if isinstance(tipos, str):
        tipos = tipos.split(',')
    normalizados = set()
    for tipo in tipos:
        clave = str(tipo or '').strip().lower()
        if not clave:
            continue
        if clave not in _TIPOS_VALIDOS:
            raise ValueError(f'Tipo de actividad no válido: {tipo}')
        normalizados.add(clave)
    return normalizados


def _fuente_incluida(tipos, *claves):
    return not tipos or bool(tipos.intersection(claves))


def _filtrar_cursor(qs, campo, rango, cursor):
    if cursor is None:
        return qs
    if cursor.rango is None:
        return qs.filter(**{f'{campo}__lt': cursor.fecha_hora})
    if rango < cursor.rango:
        return qs.filter(**{f'{campo}__lte': cursor.fecha_hora})
    if rango == cursor.rango:
        return qs.filter(
            Q(**{f'{campo}__lt': cursor.fecha_hora})
            | Q(**{f'{campo}': cursor.fecha_hora, 'pk__lt': cursor.pk})
        )
    return qs.filter(**{f'{campo}__lt': cursor.fecha_hora})


def _cliente_usuario(usuario):
    try:
        return usuario.cliente
    except AttributeError:
        return None


def _cliente_evento(cliente, usuario):
    if cliente is None:
        return None
    usuario_nombre = getattr(usuario, 'username', None)
    if not usuario_nombre:
        usuario_nombre = getattr(cliente.user, 'username', '')
    return {
        'id': cliente.id,
        'numero_cliente': cliente.numero_cliente,
        'nombre': cliente.nombre,
        'usuario': usuario_nombre,
    }


def _dispositivo(user_agent):
    texto = (user_agent or '').lower()
    if any(clave in texto for clave in _MOVIL):
        return 'el celular'
    return 'la computadora'


def _evento(*, identificador, tipo, subtipo, fecha_hora, rango, pk, titulo,
            detalle='', articulo=None, cliente=None, usuario=None):
    return {
        'id': identificador,
        'tipo': tipo,
        'subtipo': subtipo,
        'fecha_hora': fecha_hora.isoformat(),
        'titulo': titulo,
        'detalle': detalle,
        'articulo': articulo,
        'cliente': _cliente_evento(cliente, usuario),
        '_fecha_hora': fecha_hora,
        '_rango': rango,
        '_pk': pk,
    }


def _evento_ingreso(fila):
    return _evento(
        identificador=f'ingreso-{fila.pk}', tipo='ingreso', subtipo='ingreso',
        fecha_hora=fila.inicio_sesion, rango=_RANGO['ingreso'], pk=fila.pk,
        titulo=f'Ingresó desde {_dispositivo(fila.user_agent)}',
        cliente=fila.cliente or _cliente_usuario(fila.usuario), usuario=fila.usuario,
    )


def _evento_busqueda(fila):
    return _evento(
        identificador=f'busqueda-{fila.pk}', tipo='visto', subtipo='busqueda',
        fecha_hora=fila.timestamp, rango=_RANGO['busqueda'], pk=fila.pk,
        titulo=f'Buscó «{fila.query}»',
        cliente=_cliente_usuario(fila.user), usuario=fila.user,
    )


def _evento_producto(fila):
    veces = fila.veces or 1
    return _evento(
        identificador=f'producto-{fila.pk}', tipo='visto', subtipo='producto',
        fecha_hora=fila.ultima_vez, rango=_RANGO['producto'], pk=fila.pk,
        titulo=f'Abrió {fila.articulo.nombre}',
        detalle=f'{veces} vez' if veces == 1 else f'{veces} veces',
        articulo={'clave': fila.articulo.clave, 'nombre': fila.articulo.nombre},
        cliente=fila.cliente or _cliente_usuario(fila.usuario), usuario=fila.usuario,
    )


def _evento_vista(fila):
    es_oferta = fila.tipo == 'oferta'
    return _evento(
        identificador=f'vista-{fila.pk}', tipo='visto',
        subtipo='ofertas' if es_oferta else 'discontinuados',
        fecha_hora=fila.fecha_hora, rango=_RANGO['vista'], pk=fila.pk,
        titulo=f'Vio la lista de {"Ofertas" if es_oferta else "Discontinuados"}',
        cliente=fila.cliente or _cliente_usuario(fila.usuario), usuario=fila.usuario,
    )


def _evento_consulta(fila):
    return _evento(
        identificador=f'consulta-{fila.pk}', tipo='visto', subtipo='consulta_precio',
        fecha_hora=fila.fecha_hora, rango=_RANGO['consulta'], pk=fila.pk,
        titulo=f'Consultó el precio de {fila.articulo.nombre}',
        articulo={'clave': fila.articulo.clave, 'nombre': fila.articulo.nombre},
        cliente=_cliente_usuario(fila.usuario), usuario=fila.usuario,
    )


def _evento_descarga(fila):
    total = fila.total_items or 0
    return _evento(
        identificador=f'descarga-{fila.pk}', tipo='descarga', subtipo='descarga',
        fecha_hora=fila.fecha_hora, rango=_RANGO['descarga'], pk=fila.pk,
        titulo='Descargó la lista',
        detalle=f'{total} artículo' if total == 1 else f'{total} artículos',
        cliente=_cliente_usuario(fila.usuario), usuario=fila.usuario,
    )


def obtener_actividad(*, usuario_id=None, cliente_id=None, tipos=None, desde=None,
                      hasta=None, antes_de=None, limite=LIMITE_POR_DEFECTO,
                      excluir_staff=False):
    """Página de actividad unificada, por fecha descendente.

    ``tipos`` acepta los tipos generales (ingreso, visto, descarga), los
    subtipos (busqueda, producto, ofertas, discontinuados, consulta_precio,
    descarga) o una mezcla. ``desde``/``hasta`` son fechas (o fechas y horas)
    y se interpretan en hora de Argentina. ``antes_de`` es el cursor devuelto
    en ``siguiente`` (o una fecha y hora ISO). Con ``usuario_id`` se limita a un
    usuario; con ``cliente_id``, a los usuarios de ese cliente.
    ``excluir_staff=True`` deja afuera a los usuarios staff.
    """
    try:
        limite = int(limite)
    except (TypeError, ValueError):
        raise ValueError('limite debe ser un número entero.')
    if limite < 1:
        raise ValueError('limite debe ser mayor que cero.')
    limite = min(limite, LIMITE_MAXIMO)

    tipos = _normalizar_tipos(tipos)
    if tipos.intersection({'todo', 'todos'}):
        tipos = set()

    cursor = _parsear_antes_de(antes_de)
    desde_dt = _limite_dia(desde) if desde else None
    hasta_dt = _limite_dia(hasta, fin=True) if hasta else None
    if desde and desde_dt is None:
        raise ValueError('desde no es una fecha válida.')
    if hasta and hasta_dt is None:
        raise ValueError('hasta no es una fecha válida.')

    def preparar(qs, *, usuario_campo, fecha_campo, rango):
        fecha_sel = fecha_campo
        if usuario_id is not None:
            qs = qs.filter(**{f'{usuario_campo}_id': usuario_id})
        if cliente_id is not None:
            qs = qs.filter(**{f'{usuario_campo}__cliente__id': cliente_id})
        if excluir_staff:
            qs = qs.filter(**{f'{usuario_campo}__is_staff': False})
        if desde_dt is not None:
            qs = qs.filter(**{f'{fecha_sel}__gte': desde_dt})
        if hasta_dt is not None:
            qs = qs.filter(**{f'{fecha_sel}__lte': hasta_dt})
        qs = _filtrar_cursor(qs, fecha_sel, rango, cursor)
        return qs.order_by(f'-{fecha_sel}', '-pk')[:limite + 1]

    eventos = []

    if _fuente_incluida(tipos, 'ingreso', 'ingresos'):
        qs = RegistroSesion.objects.select_related('cliente__user', 'usuario__cliente__user')
        eventos.extend(_evento_ingreso(fila) for fila in preparar(
            qs, usuario_campo='usuario', fecha_campo='inicio_sesion', rango=_RANGO['ingreso']))

    if _fuente_incluida(tipos, 'busqueda', 'busquedas', 'visto', 'vista', 'vistas'):
        qs = Busqueda.objects.select_related('user__cliente__user')
        eventos.extend(_evento_busqueda(fila) for fila in preparar(
            qs, usuario_campo='user', fecha_campo='timestamp', rango=_RANGO['busqueda']))

    if _fuente_incluida(tipos, 'producto', 'productos', 'producto_abierto', 'visto', 'vista', 'vistas'):
        qs = ProductoAbierto.objects.select_related(
            'cliente__user', 'usuario__cliente__user', 'articulo')
        eventos.extend(_evento_producto(fila) for fila in preparar(
            qs, usuario_campo='usuario', fecha_campo='ultima_vez', rango=_RANGO['producto']))

    if _fuente_incluida(tipos, 'vista', 'vistas', 'ofertas', 'discontinuados', 'visto'):
        qs = ArticuloVista.objects.select_related('cliente__user', 'usuario__cliente__user')
        tipos_vista = tipos.intersection({'ofertas', 'discontinuados'})
        if tipos_vista and not tipos.intersection({'visto', 'vista', 'vistas'}):
            permitidos = []
            if 'ofertas' in tipos_vista:
                permitidos.append('oferta')
            if 'discontinuados' in tipos_vista:
                permitidos.append('discontinuado')
            qs = qs.filter(tipo__in=permitidos)
        eventos.extend(_evento_vista(fila) for fila in preparar(
            qs, usuario_campo='usuario', fecha_campo='fecha_hora', rango=_RANGO['vista']))

    if _fuente_incluida(tipos, 'consulta', 'consultas', 'consulta_precio', 'visto', 'vista', 'vistas'):
        qs = ConsultaPrecio.objects.select_related('usuario__cliente__user', 'articulo')
        eventos.extend(_evento_consulta(fila) for fila in preparar(
            qs, usuario_campo='usuario', fecha_campo='fecha_hora', rango=_RANGO['consulta']))

    if _fuente_incluida(tipos, 'descarga', 'descargas', 'export'):
        qs = ExportEvent.objects.select_related('usuario__cliente__user')
        eventos.extend(_evento_descarga(fila) for fila in preparar(
            qs, usuario_campo='usuario', fecha_campo='fecha_hora', rango=_RANGO['descarga']))

    eventos.sort(
        key=lambda evento: (evento['_fecha_hora'], evento['_rango'], evento['_pk']),
        reverse=True,
    )

    hay_mas = len(eventos) > limite
    pagina = EventosActividad()
    ultimo_cursor = None
    for evento in eventos[:limite]:
        ultimo_cursor = _cursor_valor(evento['_fecha_hora'], evento['_rango'], evento['_pk'])
        evento.pop('_fecha_hora')
        evento.pop('_rango')
        evento.pop('_pk')
        pagina.append(evento)
    if hay_mas:
        pagina.siguiente = ultimo_cursor
    return pagina
