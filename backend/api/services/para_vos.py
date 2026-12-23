"""Sugerencias "Para vos": reposición, afines y ofertas en una sola lista.

Combina lo que al cliente ya le toca reponer, lo que va con lo que compra y,
si falta, ofertas. Las compras de FASA se leen una sola vez por cliente y se
comparten con las sugerencias de reposición (misma caché).

La lógica pura (``calcular_afines``, ``ordenar_ofertas``, ``combinar``) no
accede a la base para poder probarla sola.
"""

import hashlib
import logging
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from math import sqrt

from django.conf import settings
from django.db import connections
from django.db.models import Q
from django.utils import timezone

from ..models import Articulos, PedidoItem
from .reposicion import (
    DIAS_PEDIDO_RECIENTE, MAXIMO_RESULTADOS, MINIMO_VENTAS_JUNTAS, _datos, _ofrecibles,
    cantidad_disponible, claves_no_fisicas, es_no_fisico, pedido_posterior,
)

logger = logging.getLogger(__name__)

MAXIMO_HABITUALES = 20
MAXIMO_REPOSICION = 8
MAXIMO_AFINES = 4
# Las ofertas solo completan hasta este total: no desplazan a lo demás.
MINIMO_RESULTADOS = 6
MAXIMO_OFERTAS = 6
MAXIMO_OFERTAS_POR_GRUPO = 2

# Una sola consulta para todos los orígenes; mismo límite de tiempo que las otras.
SQL_RELACIONADOS = """
    SELECT /*+ MAX_EXECUTION_TIME(3000) */ producto_base, producto_relacionado, score
    FROM productos_relacionados
    WHERE producto_base IN ({marcas}) AND activo = 1 AND ventas_juntas >= %s
"""


def _clave(valor):
    """Clave normalizada: FASA suele dejar espacios al final."""
    return str(valor or '').strip()


def _normalizar_nombre(nombre):
    """Nombre comparable: sin espacios de más ni mayúsculas."""
    return ' '.join(str(nombre or '').split()).upper()


def leer_relacionados_para_vos(claves):
    """(producto_base, producto_relacionado, score) de todos los orígenes juntos."""
    claves = [_clave(c) for c in claves if _clave(c)]
    if not claves:
        return []
    marcas = ', '.join(['%s'] * len(claves))
    with connections['fasa'].cursor() as cursor:
        cursor.execute(SQL_RELACIONADOS.format(marcas=marcas), [*claves, MINIMO_VENTAS_JUNTAS])
        return [(_clave(base), _clave(relacionado), score) for base, relacionado, score in cursor.fetchall()]


def calcular_afines(relacionados, habituales, comprados):
    """Productos que van con lo que el cliente compra, los mejores primero.

    ``relacionados``: (base, relacionado, score). ``habituales``: [{'clave',
    'compras'}] con los más comprados primero. ``comprados``: claves que el
    cliente ya llevó en 24 meses (no se ofrecen como afín).

    Puntaje: suma de ``score * raíz(compras del origen)``. ``porque`` es el
    origen que más aportó.
    """
    origenes = {_clave(h['clave']): h['compras'] for h in habituales}
    puntajes = defaultdict(float)
    aportes = defaultdict(lambda: defaultdict(float))
    for base, relacionado, score in relacionados:
        base, relacionado = _clave(base), _clave(relacionado)
        if not relacionado or relacionado in comprados or base not in origenes:
            continue
        # score puede venir nulo, como texto o como Decimal según el motor.
        aporte = float(score or 0) * sqrt(origenes[base])
        puntajes[relacionado] += aporte
        aportes[relacionado][base] += aporte

    afines = []
    for clave, puntaje in puntajes.items():
        porque = max(
            sorted(aportes[clave]),
            key=lambda origen: (aportes[clave][origen], origenes[origen]),
        )
        afines.append({'clave': clave, 'puntaje': puntaje, 'porque': porque})
    afines.sort(key=lambda a: (-a['puntaje'], a['clave']))
    return afines


def ordenar_ofertas(ofertas, grupos, cliente, hoy):
    """Primero las ofertas de grupos que el cliente compra y después el resto.

    Dentro de cada parte el orden es estable durante el día y distinto cada día
    y por cliente: hash de fecha, cliente y clave. Nunca ``random``.

    ``ofertas``: [{'clave', 'grupo', 'nombre'}]. ``grupos``: grupos que el cliente
    compra. Deja una sola oferta por nombre y hasta ``MAXIMO_OFERTAS_POR_GRUPO``
    por grupo; el resto queda después, para completar si hace falta.
    """
    grupos = {_clave(g) for g in grupos if _clave(g)}

    def marca(oferta):
        texto = f'{hoy.isoformat()}:{cliente}:{_clave(oferta["clave"])}'
        return hashlib.sha256(texto.encode()).hexdigest()

    del_grupo = [o for o in ofertas if _clave(o.get('grupo')) in grupos]
    resto = [o for o in ofertas if _clave(o.get('grupo')) not in grupos]
    ordenadas = sorted(del_grupo, key=marca) + sorted(resto, key=marca)

    # Hay claves distintas con el mismo nombre: se ofrece una sola.
    unicas, nombres = [], set()
    for oferta in ordenadas:
        nombre = _normalizar_nombre(oferta.get('nombre'))
        if nombre and nombre in nombres:
            continue
        if nombre:
            nombres.add(nombre)
        unicas.append(oferta)

    primeras, restantes, por_grupo = [], [], defaultdict(int)
    for oferta in unicas:
        grupo = _clave(oferta.get('grupo'))
        if grupo and por_grupo[grupo] >= MAXIMO_OFERTAS_POR_GRUPO:
            restantes.append(oferta)
            continue
        if grupo:
            por_grupo[grupo] += 1
        primeras.append(oferta)
    return primeras + restantes


def combinar(reposicion, afines, ofertas, limite=MAXIMO_RESULTADOS):
    """Orden final sin huecos: 2 de reposición, 1 afín, el resto y ofertas.

    Reposición hasta 8, afines hasta 4 y ofertas solo para completar
    ``MINIMO_RESULTADOS``.
    """
    reposicion = reposicion[:MAXIMO_REPOSICION]
    afines = afines[:MAXIMO_AFINES]
    combinado = reposicion[:2] + afines[:1] + reposicion[2:] + afines[1:]
    faltan = max(0, MINIMO_RESULTADOS - len(combinado))
    return (combinado + ofertas[:faltan])[:limite]


def _pedidos_recientes(cliente):
    """Pedidos del portal de los últimos 30 días, no cancelados, por clave."""
    pedidos = defaultdict(list)
    for clave, creado in PedidoItem.objects.filter(
        pedido__user_id=cliente.user_id,
        pedido__fecha_creacion__gte=timezone.now() - timedelta(days=DIAS_PEDIDO_RECIENTE),
    ).exclude(pedido__estado='CANCELADO').values_list('articulo_id', 'pedido__fecha_creacion'):
        pedidos[_clave(clave)].append(timezone.localtime(creado).date())
    return pedidos


def _reposicion(candidatos, pedidos, filtrar):
    """Lo que ya toca reponer, con la misma regla que ``sugerencias_reposicion``.

    Solo se descarta si hay un pedido del portal con fecha igual o posterior a
    la última compra: un pedido viejo ya quedó cubierto por la factura.
    """
    if not candidatos:
        return []
    por_clave = _ofrecibles([c['clave'] for c in candidatos], filtrar)
    resultado = []
    for datos in candidatos:
        articulo = por_clave.get(datos['clave'])
        if articulo is None:
            continue
        if pedido_posterior(pedidos, datos['clave'], datos['ultima_compra']):
            continue
        cantidad = cantidad_disponible(articulo, datos['cantidad'])
        if cantidad is None:
            continue
        resultado.append((articulo, {**datos, 'motivo': 'reposicion', 'cantidad': cantidad}))
    return resultado


def _afines(habitos, pedidos, filtrar, vistos=frozenset()):
    """Afines del cliente, sin servicios y sin repetir nombre.

    ``vistos``: nombres ya incluidos por otros motivos; se suman los de acá.
    """
    vistos = set(vistos)
    if not habitos:
        return []
    no_fisicas = claves_no_fisicas()
    habitos = [h for h in habitos if not es_no_fisico(h['clave'], no_fisicas)]
    comprados = {h['clave'] for h in habitos}
    # Los habituales se eligen después de filtrar: siguen siendo 20.
    origenes = habitos[:MAXIMO_HABITUALES]
    if not origenes:
        return []
    try:
        relacionados = leer_relacionados_para_vos([h['clave'] for h in origenes])
    except Exception:
        logger.exception('No se pudieron leer los productos relacionados para "Para vos"')
        return []
    afines = calcular_afines(relacionados, origenes, comprados)
    if not afines:
        return []
    por_clave = _ofrecibles([a['clave'] for a in afines], filtrar)
    nombres = dict(Articulos.objects.filter(
        clave__in={a['porque'] for a in afines}, empresa_id=settings.EMPRESA_ID,
    ).values_list('clave', 'nombre'))
    resultado = []
    for afin in afines:
        articulo = por_clave.get(afin['clave'])
        if articulo is None or pedidos.get(afin['clave']):
            continue
        nombre = _normalizar_nombre(articulo.nombre)
        if nombre and nombre in vistos:
            continue
        cantidad = cantidad_disponible(articulo, Decimal(1))
        if cantidad is None:
            continue
        if nombre:
            vistos.add(nombre)
        resultado.append((articulo, {
            'motivo': 'afin', 'cantidad': cantidad, 'porque': _clave(nombres.get(afin['porque'])),
        }))
        if len(resultado) >= MAXIMO_AFINES:
            break
    return resultado


def _grupos_comprados(habitos):
    if not habitos:
        return set()
    no_fisicas = claves_no_fisicas()
    claves = [h['clave'] for h in habitos if not es_no_fisico(h['clave'], no_fisicas)]
    if not claves:
        return set()
    grupos = Articulos.objects.filter(
        clave__in=claves, empresa_id=settings.EMPRESA_ID,
    ).values_list('grupo', flat=True)
    return {_clave(grupo) for grupo in grupos} - {''}


def _ofertas(habitos, pedidos, filtrar, hoy, cliente, excluir, nombres=frozenset()):
    """Ofertas pedibles, una por nombre y hasta dos por grupo.

    Se descarta primero lo que no se puede ofrecer (excluidas, pedidas hace
    poco, no visibles, sin stock, nombres ya incluidos) y recién después se
    ordena y se elige una por nombre: si no, una clave sin stock elegida por el
    hash dejaría sin oferta a las demás claves con su mismo nombre.
    """
    consulta = Articulos.objects.filter(
        empresa_id=settings.EMPRESA_ID, visible='S', oferta='S',
    ).exclude(discontinuado='S').filter(
        Q(vencimiento_oferta__isnull=True) | Q(vencimiento_oferta__gte=hoy))
    if filtrar:
        consulta = filtrar(consulta)
    excluir = {_clave(c) for c in excluir}
    candidatas = [
        {'clave': _clave(clave), 'grupo': _clave(grupo), 'nombre': nombre}
        for clave, grupo, nombre in consulta.values_list('clave', 'grupo', 'nombre')
        if _clave(clave) not in excluir and not pedidos.get(_clave(clave))
    ]
    if not candidatas:
        return []
    por_clave = _ofrecibles([o['clave'] for o in candidatas], filtrar)
    nombres = set(nombres)
    disponibles = []
    for oferta in candidatas:
        articulo = por_clave.get(oferta['clave'])
        if articulo is None:
            continue
        nombre = _normalizar_nombre(articulo.nombre)
        if nombre and nombre in nombres:
            continue
        cantidad = cantidad_disponible(articulo, Decimal(1))
        if cantidad is None:
            continue
        disponibles.append((oferta, articulo, cantidad))
    if not disponibles:
        return []
    ordenadas = ordenar_ofertas(
        [oferta for oferta, _, _ in disponibles],
        _grupos_comprados(habitos), cliente, hoy,
    )
    pedibles = {oferta['clave']: (articulo, cantidad) for oferta, articulo, cantidad in disponibles}
    resultado = []
    for oferta in ordenadas:
        articulo, cantidad = pedibles[oferta['clave']]
        resultado.append((articulo, {
            'motivo': 'oferta', 'cantidad': cantidad, 'vencimiento_oferta': articulo.vencimiento_oferta,
        }))
        if len(resultado) >= MAXIMO_OFERTAS:
            break
    return resultado


def sugerencias_para_vos(cliente, filtrar=None, hoy=None, limite=MAXIMO_RESULTADOS):
    """Lista de (articulo, datos) con motivo reposición, afín u oferta.

    ``filtrar`` recibe el queryset de artículos y aplica las reglas del catálogo
    (artículos ocultos), igual que en reposición.
    """
    hoy = hoy or timezone.localdate()
    datos = _datos(cliente, hoy)
    pedidos = _pedidos_recientes(cliente)

    reposicion = _reposicion(datos['candidatos'], pedidos, filtrar)
    # Los afines y las ofertas no repiten el nombre de algo ya incluido. La
    # reposición queda como está, aunque repita nombre.
    nombres = {_normalizar_nombre(articulo.nombre) for articulo, _ in reposicion} - {''}
    afines = _afines(datos['habitos'], pedidos, filtrar, nombres)
    nombres |= {_normalizar_nombre(articulo.nombre) for articulo, _ in afines} - {''}
    base = combinar(reposicion, afines, [])
    ofertas = _ofertas(
        datos['habitos'], pedidos, filtrar, hoy, cliente.numero_cliente,
        {articulo.clave for articulo, _ in base}, nombres,
    )
    return combinar(reposicion, afines, ofertas, limite)
