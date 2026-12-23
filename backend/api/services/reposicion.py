"""Sugerencias de compra: reposición y productos que se venden juntos.

Reposición es lo que el cliente compra seguido y ya le tocaría.

Usa las compras facturadas en FASA (vista ``facturas``), no solo los pedidos
del portal. Se calcula por cliente en el momento (la consulta tarda ~0,3 s) y
se guarda unas horas en memoria; el stock, la visibilidad y los pedidos
recientes del portal se revisan siempre, porque cambian durante el día.

Si FASA no responde no hay sugerencias, pero el portal sigue funcionando.
"""

import logging
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from statistics import median, median_low

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.utils import timezone

from ..models import Articulos, PedidoItem

logger = logging.getLogger(__name__)

MESES_HISTORIA = 24
MINIMO_COMPRAS = 3
# Facturas separadas por hasta 2 días son la misma compra (entregas partidas).
DIAS_MISMA_COMPRA = 2
MINIMO_DIAS_CICLO = 5
# Se ofrece un poco antes de cumplir el ciclo y se abandona cuando el cliente
# lleva demasiado tiempo sin comprarlo: probablemente ya no lo usa.
ADELANTO = 0.8
CICLOS_ABANDONO = 3
MARGEN_ABANDONO_DIAS = 30
DIAS_PEDIDO_RECIENTE = 30
CACHE_SEGUNDOS = 6 * 60 * 60
CACHE_SEGUNDOS_ERROR = 5 * 60
MAXIMO_CANDIDATOS = 60
MAXIMO_RESULTADOS = 12

# El límite de tiempo es un hint de MySQL; para otros motores es un comentario.
SQL_COMPRAS = """
    SELECT /*+ MAX_EXECUTION_TIME(5000) */ CLAVE, FECHA, SUM(CANTIDAD)
    FROM facturas
    WHERE cliente = %s
      AND empresa_id = %s
      AND CODIGO LIKE %s
      AND CANTIDAD > 0
      AND FECHA >= %s
    GROUP BY CLAVE, FECHA
"""

# Tabla que FASA calcula con las ventas: qué productos salen en la misma factura.
SQL_RELACIONADOS = """
    SELECT /*+ MAX_EXECUTION_TIME(3000) */ producto_relacionado
    FROM productos_relacionados
    WHERE producto_base = %s AND activo = 1 AND ventas_juntas >= %s
    ORDER BY score DESC, producto_relacionado
    LIMIT 20
"""
MINIMO_VENTAS_JUNTAS = 3
MAXIMO_RELACIONADOS = 3


def leer_compras(numero_cliente, desde):
    """Compras facturadas: lista de (clave, fecha, cantidad)."""
    with connections['fasa'].cursor() as cursor:
        # CODIGO F, FS…: facturas. Las C son notas de crédito y las D, de débito.
        cursor.execute(SQL_COMPRAS, [numero_cliente, settings.EMPRESA_ID, 'F%', desde])
        return [(str(c or '').strip(), f, q) for c, f, q in cursor.fetchall()]


def _agrupar(movimientos):
    """Une en una sola compra las facturas separadas por pocos días."""
    compras = []
    for fecha, cantidad in sorted(movimientos, key=lambda m: m[0]):
        if compras and (fecha - compras[-1][0]).days <= DIAS_MISMA_COMPRA:
            compras[-1] = (fecha, compras[-1][1] + cantidad)
        else:
            compras.append((fecha, cantidad))
    return compras


def calcular_reposicion(compras, hoy):
    """Productos que ya tocaría reponer, primero los que más veces compró.

    Función pura: recibe (clave, fecha, cantidad) y no accede a la base.
    """
    por_clave = defaultdict(list)
    for clave, fecha, cantidad in compras:
        if clave and fecha and fecha <= hoy:
            por_clave[clave].append((fecha, Decimal(str(cantidad))))

    candidatos = []
    for clave, movimientos in por_clave.items():
        agrupadas = _agrupar(movimientos)
        if len(agrupadas) < MINIMO_COMPRAS:
            continue
        fechas = [fecha for fecha, _ in agrupadas]
        ciclo = max(MINIMO_DIAS_CICLO, round(median(
            (b - a).days for a, b in zip(fechas, fechas[1:]))))
        dias = (hoy - fechas[-1]).days
        if dias < ciclo * ADELANTO or dias > ciclo * CICLOS_ABANDONO + MARGEN_ABANDONO_DIAS:
            continue
        candidatos.append({
            'clave': clave,
            'compras': len(agrupadas),
            'cada_dias': ciclo,
            'dias_desde': dias,
            'ultima_compra': fechas[-1],
            # median_low: siempre una cantidad que el cliente realmente llevó.
            'cantidad': median_low([cantidad for _, cantidad in agrupadas[-5:]]),
        })
    candidatos.sort(key=lambda c: (-c['compras'], -c['dias_desde'] / c['cada_dias'], c['clave']))
    return candidatos[:MAXIMO_CANDIDATOS]


def cantidad_disponible(articulo, cantidad):
    """Ajusta la cantidad a cajas completas y al stock. None si no alcanza."""
    stock = articulo.stock_efectivo if articulo.stock_efectivo is not None else articulo.stock
    stock = Decimal(str(stock or 0))
    if stock <= 0:
        return None
    caja = Decimal(str(articulo.mts2 or 0)).quantize(Decimal('0.001'))
    if (articulo.campoa1 or '').lower() == 'a' and caja > 0:
        # El stock de estos artículos está en otra unidad: no se compara, igual
        # que hace la pantalla de productos al agregar.
        cajas = max(Decimal(1), (cantidad / caja).to_integral_value(ROUND_CEILING))
        return cajas * caja
    if stock < 1:
        return None
    if cantidad > stock:
        return stock.to_integral_value(ROUND_FLOOR)
    # El portal no admite menos de una unidad.
    return max(Decimal(1), cantidad)


def _ofrecibles(claves, filtrar=None):
    """Artículos que el cliente puede ver y pedir, por clave."""
    articulos = Articulos.objects.filter(
        clave__in=claves, empresa_id=settings.EMPRESA_ID, visible='S',
    ).exclude(discontinuado='S')
    if filtrar:
        articulos = filtrar(articulos)
    return {str(a.clave).strip(): a for a in articulos}


def _candidatos(cliente, hoy):
    clave_cache = f'reposicion:v1:{settings.EMPRESA_ID}:{cliente.numero_cliente}:{hoy.isoformat()}'
    guardados = cache.get(clave_cache)
    if guardados is not None:
        return guardados
    try:
        compras = leer_compras(cliente.numero_cliente, hoy - timedelta(days=MESES_HISTORIA * 30))
        candidatos, segundos = calcular_reposicion(compras, hoy), CACHE_SEGUNDOS
    except Exception:
        logger.exception('No se pudieron leer las compras para sugerir reposición')
        candidatos, segundos = [], CACHE_SEGUNDOS_ERROR
    cache.set(clave_cache, candidatos, segundos)
    return candidatos


def sugerencias_reposicion(cliente, filtrar=None, hoy=None, limite=MAXIMO_RESULTADOS):
    """Lista de (articulo, datos) lista para ofrecer.

    ``filtrar`` recibe el queryset de artículos y le aplica las reglas del
    catálogo (artículos ocultos), para no ofrecer algo que no se puede ver.
    """
    hoy = hoy or timezone.localdate()
    candidatos = _candidatos(cliente, hoy)
    if not candidatos:
        return []

    claves = [c['clave'] for c in candidatos]
    por_clave = _ofrecibles(claves, filtrar)

    # Lo que ya pidió por el portal y todavía no se facturó no le falta.
    pedidos = defaultdict(list)
    for clave, creado in PedidoItem.objects.filter(
        pedido__user_id=cliente.user_id,
        pedido__fecha_creacion__gte=timezone.now() - timedelta(days=DIAS_PEDIDO_RECIENTE),
        articulo_id__in=claves,
    ).exclude(pedido__estado='CANCELADO').values_list('articulo_id', 'pedido__fecha_creacion'):
        pedidos[str(clave).strip()].append(timezone.localtime(creado).date())

    resultado = []
    for datos in candidatos:
        articulo = por_clave.get(datos['clave'])
        if articulo is None:
            continue
        if any(fecha >= datos['ultima_compra'] for fecha in pedidos[datos['clave']]):
            continue
        cantidad = cantidad_disponible(articulo, datos['cantidad'])
        if cantidad is None:
            continue
        resultado.append((articulo, {**datos, 'cantidad': cantidad}))
        if len(resultado) >= limite:
            break
    return resultado


def leer_relacionados(clave):
    """Claves que otros clientes llevaron en la misma factura, las mejores primero."""
    with connections['fasa'].cursor() as cursor:
        cursor.execute(SQL_RELACIONADOS, [clave, MINIMO_VENTAS_JUNTAS])
        return [str(fila[0] or '').strip() for fila in cursor.fetchall()]


def sugerencias_relacionadas(clave, filtrar=None, limite=MAXIMO_RELACIONADOS):
    """Lista de (articulo, cantidad) para ofrecer junto con ``clave``."""
    clave = str(clave or '').strip()
    if not clave:
        return []
    clave_cache = f'relacionados:v1:{settings.EMPRESA_ID}:{clave}'
    claves = cache.get(clave_cache)
    if claves is None:
        try:
            claves, segundos = leer_relacionados(clave), CACHE_SEGUNDOS
        except Exception:
            logger.exception('No se pudieron leer los productos relacionados')
            claves, segundos = [], CACHE_SEGUNDOS_ERROR
        cache.set(clave_cache, claves, segundos)
    claves = [c for c in claves if c and c != clave]
    if not claves:
        return []
    por_clave = _ofrecibles(claves, filtrar)
    resultado = []
    for relacionada in claves:
        articulo = por_clave.get(relacionada)
        cantidad = cantidad_disponible(articulo, Decimal(1)) if articulo else None
        if cantidad is not None:
            resultado.append((articulo, cantidad))
        if len(resultado) >= limite:
            break
    return resultado
