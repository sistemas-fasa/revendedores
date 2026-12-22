"""Estadísticas del panel de staff.

Calcula, para los últimos N días (7, 30, 90 o 365):

- ventas y cantidad de pedidos por día, sin cancelados, con los días sin
  ventas incluidos y el total del período anterior;
- clientes activos (usuarios distintos con algún ingreso);
- ingresos por hora (promedio diario) y por dispositivo;
- rankings de productos abiertos, favoritos y consultados, y de palabras
  buscadas (sin distinguir mayúsculas ni espacios de más).

Todo se agrupa en Python por día de Argentina: no usa ``extra()`` ni
funciones propias de un motor, así que da igual en SQLite o MySQL. La cantidad
de consultas a la base es fija, no depende de cuántos datos haya.

Este módulo no depende de ``request``: la vista valida ``dias`` y devuelve el
resultado tal cual.
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Count, Sum
from django.utils import timezone

from ..models import (
    Busqueda,
    ConsultaPrecio,
    Favorito,
    Pedido,
    ProductoAbierto,
    RegistroSesion,
)

ZONA_AR = ZoneInfo('America/Argentina/Buenos_Aires')
DIAS_VALIDOS = (7, 30, 90, 365)
TOPE_RANKING = 10

_MOVIL = (
    'mobile', 'android', 'iphone', 'ipad', 'ipod', 'windows phone', 'blackberry',
    'opera mini', 'iemobile', 'tablet', 'phone', 'silk', 'kindle', 'whatsapp',
    'fb_iab', 'fban', 'fbav', 'instagram', 'line/', 'micromessenger', 'wv',
)
_ESCRITORIO = (
    'windows nt', 'macintosh', 'x11', 'linux x86_64', 'cros', 'ubuntu', 'fedora',
    'freebsd',
)


def _inicio(dia):
    """Medianoche de Argentina del día indicado."""
    return datetime.combine(dia, time.min, tzinfo=ZONA_AR)


def _hoy():
    return timezone.now().astimezone(ZONA_AR).date()


def _dispositivo(user_agent):
    texto = (user_agent or '').lower()
    if not texto.strip():
        return 'otro'
    if any(clave in texto for clave in _MOVIL):
        return 'celular'
    if any(clave in texto for clave in _ESCRITORIO):
        return 'escritorio'
    return 'otro'


def _normalizar_busqueda(texto):
    return ' '.join(str(texto or '').lower().split())


def _ranking_articulos(qs, campo_total):
    # order_by() vacío: el ordering por defecto del modelo no debe colarse en
    # el GROUP BY (MySQL con ONLY_FULL_GROUP_BY lo rechazaría).
    filas = (
        qs.order_by()
        .values('articulo__clave', 'articulo__nombre')
        .annotate(total=campo_total)
        .order_by('-total', 'articulo__nombre')[:TOPE_RANKING]
    )
    return [
        {
            'clave': fila['articulo__clave'],
            'nombre': fila['articulo__nombre'],
            'total': fila['total'],
        }
        for fila in filas
    ]


def calcular_estadisticas(dias=30, hoy=None):
    """Devuelve el diccionario de estadísticas de los últimos ``dias``.

    ``dias`` debe ser 7, 30, 90 o 365; cualquier otro valor lanza ValueError.
    ``hoy`` se acepta para tests; por defecto es el día de Argentina.
    """
    try:
        dias = int(dias)
    except (TypeError, ValueError):
        raise ValueError('dias no es válido')
    if dias not in DIAS_VALIDOS:
        raise ValueError('dias debe ser 7, 30, 90 o 365')

    hoy = hoy or _hoy()
    inicio = hoy - timedelta(days=dias - 1)
    fin = hoy + timedelta(days=1)
    inicio_dt = _inicio(inicio)
    fin_dt = _inicio(fin)
    previo_inicio = inicio - timedelta(days=dias)
    previo_dt = _inicio(previo_inicio)

    dias_lista = [(inicio + timedelta(days=i)).isoformat() for i in range(dias)]
    dias_previos = [(previo_inicio + timedelta(days=i)).isoformat() for i in range(dias)]

    # --- Ventas y pedidos por día (sin cancelados), período y anterior ---
    ventas_por_dia = {dia: 0.0 for dia in dias_lista}
    pedidos_por_dia = {dia: 0 for dia in dias_lista}
    total_ventas = 0.0
    total_pedidos = 0
    anterior_ventas = 0.0
    anterior_pedidos = 0
    ventas_previas = {dia: 0.0 for dia in dias_previos}
    pedidos_previos = {dia: 0 for dia in dias_previos}

    pedidos = (
        Pedido.objects
        .filter(fecha_creacion__gte=previo_dt, fecha_creacion__lt=fin_dt)
        .exclude(estado='CANCELADO')
        .values_list('fecha_creacion', 'total')
    )
    for fecha_creacion, total in pedidos:
        dia = timezone.localtime(fecha_creacion, ZONA_AR).date().isoformat()
        monto = float(total or 0)
        if dia in ventas_por_dia:
            ventas_por_dia[dia] += monto
            pedidos_por_dia[dia] += 1
            total_ventas += monto
            total_pedidos += 1
        elif dia in ventas_previas:
            ventas_previas[dia] += monto
            pedidos_previos[dia] += 1
            anterior_ventas += monto
            anterior_pedidos += 1

    # --- Ingresos: clientes activos, por hora y por dispositivo ---
    conteo_horas = [0] * 24
    dispositivos = {'celular': 0, 'escritorio': 0, 'otro': 0}
    usuarios_activos = set()
    sesiones = (
        RegistroSesion.objects
        .filter(inicio_sesion__gte=inicio_dt, inicio_sesion__lt=fin_dt)
        .exclude(usuario__is_staff=True)
        .values_list('usuario_id', 'inicio_sesion', 'user_agent')
    )
    for usuario_id, inicio_sesion, user_agent in sesiones:
        usuarios_activos.add(usuario_id)
        conteo_horas[timezone.localtime(inicio_sesion, ZONA_AR).hour] += 1
        dispositivos[_dispositivo(user_agent)] += 1

    ingresos_por_hora = [
        {'hora': hora, 'promedio': round(conteo / dias, 2)}
        for hora, conteo in enumerate(conteo_horas)
    ]

    # --- Rankings de productos (siempre con EMPRESA_ID) ---
    empresa_id = getattr(settings, 'EMPRESA_ID', 1)
    productos_abiertos = _ranking_articulos(
        ProductoAbierto.objects.filter(
            ultima_vez__gte=inicio_dt, ultima_vez__lt=fin_dt,
            articulo__empresa_id=empresa_id,
        ).exclude(usuario__is_staff=True),
        Sum('veces'),
    )
    productos_favoritos = _ranking_articulos(
        Favorito.objects.filter(
            fecha_creacion__gte=inicio_dt, fecha_creacion__lt=fin_dt,
            articulo__empresa_id=empresa_id,
        ).exclude(user__is_staff=True),
        Count('id'),
    )
    productos_consultados = _ranking_articulos(
        ConsultaPrecio.objects.filter(
            fecha_hora__gte=inicio_dt, fecha_hora__lt=fin_dt,
            articulo__empresa_id=empresa_id,
        ).exclude(usuario__is_staff=True),
        Count('id'),
    )

    # --- Palabras más buscadas (sin distinguir mayúsculas ni espacios) ---
    conteo_palabras = {}
    for query in (
        Busqueda.objects
        .filter(timestamp__gte=inicio_dt, timestamp__lt=fin_dt)
        .exclude(user__is_staff=True)
        .values_list('query', flat=True)
    ):
        clave = _normalizar_busqueda(query)
        if clave:
            conteo_palabras[clave] = conteo_palabras.get(clave, 0) + 1
    palabras_buscadas = [
        {'texto': texto, 'total': total}
        for texto, total in sorted(
            conteo_palabras.items(), key=lambda par: (-par[1], par[0])
        )[:TOPE_RANKING]
    ]

    return {
        'dias': dias,
        'desde': inicio.isoformat(),
        'hasta': hoy.isoformat(),
        'ventas_por_dia': [
            {
                'dia': dia,
                'ventas': round(ventas_por_dia[dia], 2),
                'pedidos': pedidos_por_dia[dia],
            }
            for dia in dias_lista
        ],
        'totales': {
            'ventas': round(total_ventas, 2),
            'pedidos': total_pedidos,
            'anterior_ventas': round(anterior_ventas, 2),
            'anterior_pedidos': anterior_pedidos,
        },
        'clientes_activos': len(usuarios_activos),
        'ingresos_por_hora': ingresos_por_hora,
        'ingresos_por_dispositivo': dispositivos,
        'productos_abiertos': productos_abiertos,
        'productos_favoritos': productos_favoritos,
        'productos_consultados': productos_consultados,
        'palabras_buscadas': palabras_buscadas,
    }
