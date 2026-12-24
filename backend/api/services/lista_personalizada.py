"""Lista personalizada de "Comprar": lo que le interesa a cada cliente primero.

Combina tres fuentes: lo que el cliente buscó o abrió, lo que compra y lo que
más compran los demás clientes. Cada fuente se ordena con un sorteo ponderado
determinístico (hash de fecha, usuario y clave) que cambia cada día, y después
se intercalan 2 de buscado, 1 de comprado y 1 de popular.

La lógica pura (normalización, limpieza de búsquedas, sorteo, intercalado) no
accede a la base para poder probarla sola.
"""

import hashlib
import logging
import math
import unicodedata
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.utils import timezone

from ..models import Articulos, Busqueda, ProductoAbierto
from .reposicion import _datos, _ofrecibles, cantidad_disponible

logger = logging.getLogger(__name__)

MAXIMO = 60
MAXIMO_POR_BUSQUEDA = 10
MAXIMO_BUSQUEDAS = 10
MAXIMO_POPULARES = 300
MAXIMO_POR_GRUPO = 8
MAXIMO_POR_FAMILIA = 2
MINIMO_LARGO_BUSQUEDA = 3
MINUTOS_BUSQUEDA = 2
DIAS_HISTORIA = 60
DIAS_POPULARES = 90

CACHE_CATALOGO = 10 * 60
CACHE_PARA_VOS = 10 * 60
CACHE_POPULAR = 6 * 60 * 60
CACHE_POPULAR_ERROR = 5 * 60

SQL_POPULARES = """
    SELECT /*+ MAX_EXECUTION_TIME(5000) */ CLAVE, COUNT(DISTINCT cliente) AS clientes
    FROM facturas
    WHERE empresa_id = %s AND FECHA >= %s AND CODIGO LIKE %s AND CANTIDAD > 0
    GROUP BY CLAVE ORDER BY clientes DESC, CLAVE LIMIT 300
"""


def _clave(valor):
    """Clave normalizada: FASA suele dejar espacios al final."""
    return str(valor or '').strip()


def normalizar_texto(texto):
    """Minúsculas, sin acentos y con espacios simples."""
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return ' '.join(texto.lower().split())


def _normalizar_nombre(nombre):
    return ' '.join(str(nombre or '').split()).upper()


def familia_nombre(nombre):
    """Familia del producto: nombre normalizado sin las palabras con números.

    "CHAPA CANAL.CINCA.1086 C-27" y "CHAPA CANAL.CINCA.1250 C-27" son la
    misma familia ("CHAPA"). Si no queda ninguna palabra, devuelve '' y no
    cuenta para el tope.
    """
    normalizado = _normalizar_nombre(nombre)
    return ' '.join(
        palabra for palabra in normalizado.split()
        if not any(caracter.isdigit() for caracter in palabra)
    )


def coincide_busqueda(texto, clave, nombre, descripcion):
    """Misma regla que la búsqueda del catálogo: cada palabra en algún campo."""
    palabras = normalizar_texto(texto).split()
    if not palabras:
        return False
    campos = (
        normalizar_texto(clave),
        normalizar_texto(nombre),
        normalizar_texto(descripcion),
    )
    return all(any(palabra in campo for campo in campos) for palabra in palabras)


def busquedas_limpias(busquedas):
    """Deja las búsquedas que cuentan: texto normalizado, >=3 y no parciales.

    ``busquedas`` es una secuencia cronológica de ``(query, timestamp)``.
    Entre búsquedas seguidas separadas por hasta ``MINUTOS_BUSQUEDA``, no
    cuenta la que es prefijo de su vecina anterior o siguiente: siempre queda
    la más completa (tanto al seguir escribiendo como al borrar). Devolver la
    lista también en orden cronológico.
    """
    normalizadas = []
    for query, momento in busquedas:
        texto = normalizar_texto(query)
        if len(texto) < MINIMO_LARGO_BUSQUEDA:
            continue
        normalizadas.append((texto, momento))
    normalizadas.sort(key=lambda b: b[1])

    resultado = []
    for i, (texto, momento) in enumerate(normalizadas):
        if i > 0:
            anterior, anterior_momento = normalizadas[i - 1]
            if (momento - anterior_momento <= timedelta(minutes=MINUTOS_BUSQUEDA)
                    and anterior != texto and anterior.startswith(texto)):
                continue
        if i + 1 < len(normalizadas):
            siguiente, siguiente_momento = normalizadas[i + 1]
            if (siguiente_momento - momento <= timedelta(minutes=MINUTOS_BUSQUEDA)
                    and siguiente != texto and siguiente.startswith(texto)):
                continue
        resultado.append((texto, momento))
    return resultado


def pesos_busquedas(limpias):
    """Hasta 10 búsquedas distintas: la más reciente pesa más; repetir suma.

    Devuelve ``{texto_normalizado: peso}``. El peso de cada búsqueda distinta
    es su lugar entre las 10 más recientes (10 la más nueva, 1 la décima)
    multiplicado por cuántas veces se hizo.
    """
    por_texto = defaultdict(list)
    for texto, momento in limpias:
        por_texto[texto].append(momento)
    recientes = sorted(
        por_texto.items(),
        key=lambda item: (max(item[1]), item[0]),
        reverse=True,
    )[:MAXIMO_BUSQUEDAS]
    return {
        texto: (MAXIMO_BUSQUEDAS - indice) * len(momentos)
        for indice, (texto, momentos) in enumerate(recientes)
    }


def _usuario_texto(usuario):
    if usuario is None:
        return ''
    return str(getattr(usuario, 'pk', usuario))


def sorteo(fecha, usuario, clave, peso):
    """Valor del sorteo ponderado: menor sale antes; nunca usa ``random``.

    ``u`` sale de sha256 de ``fecha:usuario:clave`` y se ordena por
    ``-log(u) / peso`` ascendente. Con más peso el valor esperado es menor,
    así que sale antes con más frecuencia, pero cambia cada día y por usuario.
    """
    texto = f'{fecha.isoformat()}:{_usuario_texto(usuario)}:{_clave(clave)}'
    digito = int(hashlib.sha256(texto.encode('utf-8')).hexdigest(), 16)
    # (0, 1) estricto para que log(u) siempre exista.
    u = (digito + 1) / (2 ** 256 + 1)
    return -math.log(u) / float(peso)


def ordenar_ponderado(items, fecha, usuario):
    """Ordena ``[(clave, peso)]`` por el sorteo ponderado determinístico."""
    validos = [
        (_clave(clave), float(peso))
        for clave, peso in items
        if _clave(clave) and peso is not None and float(peso) > 0
    ]
    return [
        clave for clave, _ in sorted(
            validos,
            key=lambda item: (sorteo(fecha, usuario, item[0], item[1]), item[0]),
        )
    ]


def intercalar(buscado, comprado, popular, limite=MAXIMO, aceptar=None):
    """2 buscado, 1 comprado, 1 popular, repetido; sin huecos.

    Si una fuente se agota, las demás ocupan su lugar. ``aceptar`` permite
    descartar candidatos (repetidos, grupo lleno) sin consumir cupo.
    """
    fuentes = [list(buscado), list(comprado), list(popular)]
    cupos = [2, 1, 1]
    indices = [0, 0, 0]
    aceptar = aceptar or (lambda clave: True)
    resultado = []

    while len(resultado) < limite:
        if all(indices[i] >= len(fuentes[i]) for i in range(3)):
            break
        for i, cupo in enumerate(cupos):
            tomados = 0
            while (tomados < cupo and indices[i] < len(fuentes[i])
                   and len(resultado) < limite):
                clave = fuentes[i][indices[i]]
                indices[i] += 1
                if aceptar(clave):
                    resultado.append(clave)
                    tomados += 1
    return resultado


def _hash_del_dia(fecha, clave):
    return hashlib.sha256(f'{fecha.isoformat()}:{_clave(clave)}'.encode('utf-8')).hexdigest()


def leer_catalogo():
    """Catálogo visible de la empresa: una sola consulta con ``values_list``."""
    return list(Articulos.objects.filter(
        empresa_id=settings.EMPRESA_ID, visible='S',
    ).values_list('clave', 'nombre', 'descripcion'))


def catalogo_visible():
    """Catálogo visible normalizado, en caché 10 minutos y compartido."""
    clave_cache = f'lista_personalizada:catalogo:v1:{settings.EMPRESA_ID}'
    catalogo = cache.get(clave_cache)
    if catalogo is None:
        try:
            filas = leer_catalogo()
        except Exception:
            logger.exception('No se pudo leer el catálogo para la lista personalizada')
            return []
        catalogo = []
        for clave, nombre, descripcion in filas:
            clave = _clave(clave)
            if not clave:
                continue
            catalogo.append((
                clave,
                normalizar_texto(clave),
                normalizar_texto(nombre),
                normalizar_texto(descripcion),
            ))
        cache.set(clave_cache, catalogo, CACHE_CATALOGO)
    return catalogo


def leer_mas_comprados(desde):
    """(clave, cantidad de clientes distintos) de los más comprados en FASA."""
    with connections['fasa'].cursor() as cursor:
        cursor.execute(SQL_POPULARES, [settings.EMPRESA_ID, desde, 'F%'])
        return [
            (_clave(clave), int(clientes or 0))
            for clave, clientes in cursor.fetchall()
            if _clave(clave) and (clientes or 0) > 0
        ]


def mas_comprados(hoy):
    """Top 300 de los últimos 90 días, en caché 6h (5 min si falla)."""
    clave_cache = f'lista_personalizada:populares:v1:{settings.EMPRESA_ID}:{hoy.isoformat()}'
    guardados = cache.get(clave_cache)
    if guardados is not None:
        return guardados
    try:
        populares = leer_mas_comprados(hoy - timedelta(days=DIAS_POPULARES))
        segundos = CACHE_POPULAR
    except Exception:
        logger.exception('No se pudieron leer los artículos más comprados de FASA')
        populares, segundos = [], CACHE_POPULAR_ERROR
    cache.set(clave_cache, populares, segundos)
    return populares


def elegir_de_busqueda(texto, catalogo, ranking_populares, hoy):
    """Hasta 10 artículos para una búsqueda: primero los más comprados.

    El resto se ordena por el hash del día. ``ranking_populares`` es
    ``{clave: posicion}``.
    """
    palabras = normalizar_texto(texto).split()
    if not palabras:
        return []
    coincidencias = [
        clave for clave, n_clave, n_nombre, n_descripcion in catalogo
        if all(p in n_clave or p in n_nombre or p in n_descripcion for p in palabras)
    ]
    if not coincidencias:
        return []
    populares = sorted(
        (clave for clave in coincidencias if clave in ranking_populares),
        key=lambda clave: ranking_populares[clave],
    )
    resto = sorted(
        (clave for clave in coincidencias if clave not in ranking_populares),
        key=lambda clave: (_hash_del_dia(hoy, clave), clave),
    )
    return (populares + resto)[:MAXIMO_POR_BUSQUEDA]


def _momento(valor):
    if isinstance(valor, datetime):
        momento = valor
    elif isinstance(valor, date):
        momento = datetime.combine(valor, time(23, 59, 59))
    else:
        momento = timezone.now()
    if timezone.is_naive(momento):
        momento = timezone.make_aware(momento)
    return momento


def _leer_busquedas(user, corte):
    return list(Busqueda.objects.filter(
        user=user,
        timestamp__gte=corte - timedelta(days=DIAS_HISTORIA),
        timestamp__lte=corte,
    ).order_by('timestamp', 'id').values_list('query', 'timestamp'))


def _leer_aperturas(user, corte):
    """Filas de aperturas del usuario hasta el corte (una por día y tipo).

    Se filtra por ``primera_vez`` (no cambia si vuelve a abrir el artículo) y
    no se usa ``veces`` (también cambia): el peso es la cantidad de filas.
    """
    return list(ProductoAbierto.objects.filter(
        usuario=user,
        primera_vez__gte=corte - timedelta(days=DIAS_HISTORIA),
        primera_vez__lte=corte,
    ).values_list('articulo_id', flat=True))


def fuente_buscado(user, corte, hoy, populares):
    """Lo buscado y lo abierto por el cliente, con su peso acumulado."""
    pesos = defaultdict(float)
    ranking = {clave: indice for indice, (clave, _) in enumerate(populares)}

    try:
        limpias = busquedas_limpias(_leer_busquedas(user, corte))
        catalogo = catalogo_visible()
        for texto, peso in pesos_busquedas(limpias).items():
            for clave in elegir_de_busqueda(texto, catalogo, ranking, hoy):
                pesos[clave] += peso
    except Exception:
        logger.exception('No se pudieron procesar las búsquedas del cliente')

    maximo_buscado = max(pesos.values(), default=0)
    try:
        aperturas = _leer_aperturas(user, corte)
    except Exception:
        logger.exception('No se pudieron leer los productos abiertos del cliente')
        aperturas = []
    # Cada fila de apertura pesa más que cualquier coincidencia de búsqueda.
    peso_apertura = maximo_buscado + 1
    for clave in aperturas:
        clave = _clave(clave)
        if clave:
            pesos[clave] += peso_apertura

    return ordenar_ponderado(pesos.items(), hoy, user)


def fuente_comprado(cliente, hoy, user):
    """Lo que el cliente compra, con peso raíz de la cantidad de compras."""
    if cliente is None:
        return []
    try:
        habitos = _datos(cliente, hoy).get('habitos', [])
    except Exception:
        logger.exception('No se pudieron leer los hábitos de compra del cliente')
        return []
    items = [
        (_clave(habito.get('clave')), math.sqrt(float(habito.get('compras') or 0)))
        for habito in habitos
    ]
    return ordenar_ponderado(items, hoy, user)


def fuente_popular(hoy, user):
    """Los más comprados por cantidad de clientes distintos, peso raíz."""
    try:
        populares = mas_comprados(hoy)
    except Exception:
        logger.exception('No se pudieron leer los artículos más comprados')
        return []
    items = [(clave, math.sqrt(float(clientes))) for clave, clientes in populares]
    return ordenar_ponderado(items, hoy, user)


def _fuente_segura(nombre, funcion, *args):
    try:
        return funcion(*args)
    except Exception:
        logger.exception('No se pudo calcular la fuente "%s" de la lista personalizada', nombre)
        return []


def claves_para_vos(cliente, filtrar, hoy):
    """Claves que el cliente ya ve en "Para vos", en caché 10 min por cliente y día."""
    if cliente is None:
        return set()
    clave_cache = (
        f'lista_personalizada:para_vos:v1:{settings.EMPRESA_ID}:'
        f'{cliente.numero_cliente}:{hoy.isoformat()}'
    )
    guardadas = cache.get(clave_cache)
    if guardadas is not None:
        return set(guardadas)
    try:
        from .para_vos import sugerencias_para_vos
        claves = [_clave(articulo.clave) for articulo, _ in sugerencias_para_vos(
            cliente, filtrar=filtrar, hoy=hoy,
        )]
    except Exception:
        logger.exception('No se pudieron calcular las sugerencias "Para vos"')
        return set()
    cache.set(clave_cache, claves, CACHE_PARA_VOS)
    return set(claves)


def claves_personalizadas(user, cliente, corte, filtrar=None, hoy=None):
    """Lista ordenada de claves (máximo 60) para el cliente.

    ``cliente`` puede ser ``None``. ``filtrar`` se aplica igual que en el
    catálogo/``_ofrecibles`` (por ejemplo ``excluir_ocultos``). Si una fuente
    falla, se registra y siguen las demás.
    """
    corte = _momento(corte)
    hoy = hoy or timezone.localtime(corte).date()

    try:
        populares = mas_comprados(hoy)
    except Exception:
        logger.exception('No se pudieron leer los artículos más comprados')
        populares = []

    buscado = _fuente_segura('buscado', fuente_buscado, user, corte, hoy, populares)
    comprado = _fuente_segura('comprado', fuente_comprado, cliente, hoy, user)
    popular = _fuente_segura('popular', fuente_popular, hoy, user)

    # Todos los candidatos de las tres fuentes se verifican en una sola consulta.
    candidatas = list(dict.fromkeys(buscado + comprado + popular))
    ofrecibles = _ofrecibles(candidatas, filtrar)
    disponibles = {}
    for clave, articulo in ofrecibles.items():
        if cantidad_disponible(articulo, Decimal(1)) is not None:
            disponibles[_clave(clave)] = articulo

    try:
        excluidas = claves_para_vos(cliente, filtrar, hoy)
    except Exception:
        logger.exception('No se pudieron calcular las sugerencias "Para vos" para excluirlas')
        excluidas = set()

    def vigentes(claves):
        return [clave for clave in claves if clave in disponibles and clave not in excluidas]

    vistos_claves, vistos_nombres = set(), set()
    por_grupo = defaultdict(int)
    por_familia = defaultdict(int)

    def aceptar(clave):
        if clave in vistos_claves:
            return False
        articulo = disponibles.get(clave)
        if articulo is None:
            return False
        nombre = _normalizar_nombre(articulo.nombre)
        if nombre and nombre in vistos_nombres:
            return False
        grupo = _clave(articulo.grupo)
        if grupo and por_grupo[grupo] >= MAXIMO_POR_GRUPO:
            return False
        familia = familia_nombre(articulo.nombre)
        if familia and por_familia[familia] >= MAXIMO_POR_FAMILIA:
            return False
        vistos_claves.add(clave)
        if nombre:
            vistos_nombres.add(nombre)
        if grupo:
            por_grupo[grupo] += 1
        if familia:
            por_familia[familia] += 1
        return True

    return intercalar(
        vigentes(buscado), vigentes(comprado), vigentes(popular),
        limite=MAXIMO, aceptar=aceptar,
    )
