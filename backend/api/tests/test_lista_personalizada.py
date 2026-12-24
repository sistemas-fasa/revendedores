"""Lista personalizada de Comprar: lógica pura y endpoint del catálogo."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    ArticuloDestacado, ArticuloOculto, Articulos, Busqueda, Cliente, Favorito, FormaPago,
    Localidades, Pedido, PedidoItem, ProductoAbierto,
)
from api.services.lista_personalizada import (
    MAXIMO, MAXIMO_POR_BUSQUEDA, MAXIMO_POR_FAMILIA, SQL_POPULARES, busquedas_limpias,
    claves_personalizadas, coincide_busqueda, elegir_de_busqueda, familia_nombre, intercalar,
    normalizar_texto, ordenar_ponderado, pesos_busquedas,
)

HOY = timezone.localdate()
POPULARES = 'api.services.lista_personalizada.leer_mas_comprados'
PARA_VOS = 'api.services.lista_personalizada.claves_para_vos'
LEER = 'api.services.reposicion.leer_compras'
NO_FISICOS = 'api.services.reposicion.leer_no_fisicos'


def _momento(dia, hora=12, minuto=0):
    return timezone.make_aware(datetime.combine(dia, time(hora, minuto)))


def _letras(n):
    """A, B, ..., Z, AA, AB... para nombres de prueba sin números."""
    letras = ''
    n += 1
    while n:
        n, resto = divmod(n - 1, 26)
        letras = chr(ord('A') + resto) + letras
    return letras


class LogicaPuraTests(SimpleTestCase):
    def test_normaliza_acentos_mayusculas_y_espacios(self):
        self.assertEqual(normalizar_texto('  CAÑO   de   Agua '), 'cano de agua')
        self.assertEqual(normalizar_texto('ÁRBOL  SECO'), 'arbol seco')
        self.assertEqual(normalizar_texto(None), '')

    def test_coincidencia_por_palabras_en_cualquier_campo(self):
        self.assertTrue(coincide_busqueda('clavo galvan', 'C1', 'Clavo', 'Galvanizado'))
        self.assertFalse(coincide_busqueda('clavo zincado', 'C1', 'Clavo', 'Galvanizado'))
        # Acentos y mayúsculas no importan, y los símbolos son literales.
        self.assertTrue(coincide_busqueda('CAÑO 1/2"', 'C2', 'Caño 1/2"', ''))
        self.assertTrue(coincide_busqueda('100%', 'C3', 'Cinta 100%', ''))
        self.assertFalse(coincide_busqueda('50%', 'C3', 'Cinta 100%', ''))
        self.assertFalse(coincide_busqueda('%_x', 'C3', 'Cinta 100%', ''))

    def test_familia_nombre_quita_palabras_con_numeros(self):
        self.assertEqual(familia_nombre('CHAPA CANAL.CINCA.1086 C-27'), 'CHAPA')
        self.assertEqual(familia_nombre(' chapa   canal.cinca.1250   c-27 '), 'CHAPA')
        self.assertEqual(familia_nombre('CAÑO 1/2 PULGADAS'), 'CAÑO PULGADAS')
        self.assertEqual(familia_nombre('1086 27'), '')
        self.assertEqual(familia_nombre(''), '')
        self.assertEqual(familia_nombre(None), '')

    def test_no_queda_el_alias_leer_populares(self):
        import api.services.lista_personalizada as servicio
        self.assertFalse(hasattr(servicio, 'leer_populares'))
        self.assertTrue(callable(servicio.leer_mas_comprados))

    def test_menos_de_tres_caracteres_no_cuenta(self):
        t0 = _momento(HOY)
        limpias = busquedas_limpias([
            ('a', t0), ('ab', t0 + timedelta(seconds=10)),
            ('abc', t0 + timedelta(seconds=20)),
        ])
        self.assertEqual([texto for texto, _ in limpias], ['abc'])

    def test_quita_lo_que_quedo_a_medio_escribir_al_extender(self):
        t0 = _momento(HOY)
        limpias = busquedas_limpias([
            ('chap', t0),
            ('chapa', t0 + timedelta(seconds=30)),
            ('chapa t101', t0 + timedelta(seconds=60)),
        ])
        self.assertEqual([texto for texto, _ in limpias], ['chapa t101'])

    def test_al_borrar_queda_la_busqueda_mas_completa(self):
        t0 = _momento(HOY)
        limpias = busquedas_limpias([
            ('martillo', t0),
            ('marti', t0 + timedelta(seconds=20)),
            ('mart', t0 + timedelta(seconds=40)),
        ])
        self.assertEqual([texto for texto, _ in limpias], ['martillo'])

        limpias = busquedas_limpias([
            ('chap', t0),
            ('chapa', t0 + timedelta(seconds=10)),
            ('chap', t0 + timedelta(seconds=20)),
            ('cha', t0 + timedelta(seconds=30)),
        ])
        self.assertEqual([texto for texto, _ in limpias], ['chapa'])

        limpias = busquedas_limpias([
            ('chapa t101', t0),
            ('chapa', t0 + timedelta(seconds=20)),
            ('cha', t0 + timedelta(seconds=40)),
        ])
        self.assertEqual([texto for texto, _ in limpias], ['chapa t101'])

    def test_si_la_siguiente_llega_despues_de_dos_minutos_ambas_cuentan(self):
        t0 = _momento(HOY)
        limpias = busquedas_limpias([
            ('chap', t0),
            ('chapa', t0 + timedelta(minutes=2, seconds=1)),
        ])
        self.assertEqual([texto for texto, _ in limpias], ['chap', 'chapa'])

    def test_repetir_la_misma_busqueda_suma_peso(self):
        t0 = _momento(HOY)
        limpias = busquedas_limpias([
            ('clavo', t0), ('clavo', t0 + timedelta(hours=1)),
            ('tornillo', t0 + timedelta(hours=2)),
        ])
        pesos = pesos_busquedas(limpias)
        # tornillo es la distinta más reciente (10) y clavo repitió dos veces (9*2).
        self.assertEqual(pesos, {'tornillo': 10, 'clavo': 18})

    def test_una_busqueda_aporta_hasta_diez_con_populares_primero(self):
        catalogo = [
            (f'C{i:02d}', f'c{i:02d}', 'clavo', '') for i in range(15)
        ]
        populares = {'C10': 0, 'C11': 1}
        elegidos = elegir_de_busqueda('clavo', catalogo, populares, HOY)
        self.assertEqual(len(elegidos), MAXIMO_POR_BUSQUEDA)
        self.assertEqual(elegidos[:2], ['C10', 'C11'])
        self.assertEqual(len(set(elegidos)), MAXIMO_POR_BUSQUEDA)

    def test_sorteo_estable_en_el_dia_y_distinto_al_siguiente_y_entre_usuarios(self):
        items = [(f'K{i}', 1) for i in range(20)]
        usuario = User(pk=1, username='u1')
        otro = User(pk=2, username='u2')
        hoy = ordenar_ponderado(items, HOY, usuario)
        self.assertEqual(hoy, ordenar_ponderado(items, HOY, usuario))
        self.assertNotEqual(hoy, ordenar_ponderado(items, HOY + timedelta(days=1), usuario))
        self.assertNotEqual(hoy, ordenar_ponderado(items, HOY, otro))

    def test_mas_peso_sale_antes_con_mas_frecuencia(self):
        items = [('PESADO', 4), ('LIVIANO', 1)]
        usuario = User(pk=1, username='u1')
        primero_pesado = 0
        for dias in range(200):
            orden = ordenar_ponderado(items, HOY + timedelta(days=dias), usuario)
            primero_pesado += orden[0] == 'PESADO'
        # P(PESADO primero) = 4/5 = 160 de 200.
        self.assertGreater(primero_pesado, 120)

    def test_intercala_2_1_1_y_rellena_sin_huecos(self):
        self.assertEqual(
            intercalar(['B1', 'B2', 'B3', 'B4'], ['C1', 'C2'], ['P1', 'P2']),
            ['B1', 'B2', 'C1', 'P1', 'B3', 'B4', 'C2', 'P2'],
        )
        # Se agota buscado: las otras siguen sin dejar huecos.
        self.assertEqual(
            intercalar(['B1'], ['C1', 'C2', 'C3'], ['P1', 'P2']),
            ['B1', 'C1', 'P1', 'C2', 'P2', 'C3'],
        )
        self.assertEqual(intercalar([], [], []), [])
        self.assertEqual(len(intercalar(
            [f'B{i}' for i in range(100)], [], [], limite=MAXIMO)), MAXIMO)

    def test_intercalar_respeta_el_aceptar_sin_consumir_cupo(self):
        resultado = intercalar(['B1', 'B2', 'B3'], ['C1'], ['P1'], aceptar=lambda c: c != 'B2')
        self.assertEqual(resultado, ['B1', 'B3', 'C1', 'P1'])

    def test_consulta_popular_tiene_limite_y_forma_esperada(self):
        self.assertIn('MAX_EXECUTION_TIME(5000)', SQL_POPULARES)
        self.assertIn('COUNT(DISTINCT cliente)', SQL_POPULARES)
        self.assertIn("CODIGO LIKE %s", SQL_POPULARES)
        self.assertIn('LIMIT 300', SQL_POPULARES)


class ListaPersonalizadaApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.localidad = Localidades.objects.create(codigo='8899', nombre='Localidad')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado', descuento=0, punitorio=0)
        self.user = User.objects.create_user(username='cliente')
        self.cliente = self._cliente(self.user, '10001')
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        self._articulos_creados = 0

    def _cliente(self, user, numero):
        return Cliente.objects.create(
            user=user, numero_cliente=numero, nombre=f'Cliente {numero}', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago, tipo_responsable_iva='C')

    def articulo(self, clave, **extra):
        nombre = extra.pop('nombre', None)
        if nombre is None:
            nombre = f'Producto {_letras(self._articulos_creados)}'
        self._articulos_creados += 1
        datos = dict(
            nombre=nombre, unidad='UN', peso=1, pblret1=10, pblrep1=10,
            pblret4=10, pblrep4=10, ultact=HOY, visible='S', descripcion='d',
            stock=1000, empresa_id=settings.EMPRESA_ID)
        return Articulos.objects.create(clave=clave, **{**datos, **extra})

    def buscar(self, query, cuando):
        fila = Busqueda.objects.create(user=self.user, query=query)
        Busqueda.objects.filter(pk=fila.pk).update(timestamp=cuando)
        return fila

    def abrir(self, articulo, cuando, veces=1, tipo='detalle'):
        return ProductoAbierto.objects.create(
            usuario=self.user, cliente=self.cliente, articulo=articulo, tipo=tipo,
            fecha=cuando.date(), veces=veces, primera_vez=cuando, ultima_vez=cuando)

    def pedir(self, params=None, populares=(), compras=(), para_vos=(), no_fisicos=()):
        parametros = {'personalizado': 1, 'page_size': 100}
        if params and 'personalizado' in params:
            parametros.pop('personalizado')
        parametros.update(params or {})
        with mock.patch(POPULARES, return_value=list(populares)), \
                mock.patch(LEER, return_value=list(compras)), \
                mock.patch(NO_FISICOS, return_value=set(no_fisicos)), \
                mock.patch(PARA_VOS, return_value=set(para_vos)):
            respuesta = self.api.get('/api/articulos/', parametros)
        self.assertEqual(respuesta.status_code, 200)
        return respuesta

    def claves(self, params=None, **kwargs):
        return [fila['clave'] for fila in self.pedir(params, **kwargs).data['results']]

    # --- orden y fuentes ---

    def test_lo_buscado_aparece_al_principio(self):
        for clave in ('CLAVO', 'TORNILLO', 'MARTILLO'):
            self.articulo(clave, nombre=clave.capitalize())
        self.buscar('clavo', timezone.now() - timedelta(hours=1))
        claves = self.claves(populares=[('TORNILLO', 20), ('MARTILLO', 10)])
        self.assertEqual(claves[0], 'CLAVO')
        self.assertEqual(set(claves), {'CLAVO', 'TORNILLO', 'MARTILLO'})

    def test_lo_abierto_aparece_al_principio(self):
        abierto = self.articulo('ABIERTO')
        self.articulo('OTRO')
        self.abrir(abierto, timezone.now() - timedelta(hours=2), veces=3)
        self.assertEqual(self.claves(populares=[('OTRO', 50)]), ['ABIERTO', 'OTRO'])

    def test_lo_buscado_usa_acentos_y_mayusculas_y_varias_palabras(self):
        self.articulo('CANO1', nombre='Caño de Hierro', descripcion='galvanizado')
        self.articulo('CANO2', nombre='Caño de Hierro', descripcion='pintado')
        self.articulo('OTRO', nombre='Tornillo')
        self.buscar('  CAÑO   galvanizado ', timezone.now() - timedelta(hours=1))
        claves = self.claves()
        self.assertEqual(claves[0], 'CANO1')
        self.assertEqual(len(claves), 3)

    def test_lo_comprado_aparece_al_principio(self):
        self.articulo('COMPRADO')
        self.articulo('POPULAR')
        compras = [('COMPRADO', HOY - timedelta(days=5), Decimal(2))]
        claves = self.claves(populares=[('POPULAR', 10)], compras=compras)
        self.assertEqual(claves, ['COMPRADO', 'POPULAR'])

    def test_lo_popular_aparece_al_principio(self):
        for clave in ('P1', 'P2', 'P3', 'RESTO'):
            self.articulo(clave)
        claves = self.claves(populares=[('P1', 30), ('P2', 20), ('P3', 5)])
        self.assertEqual(set(claves[:3]), {'P1', 'P2', 'P3'})
        self.assertEqual(claves[3:], ['RESTO'])

    def test_no_incluye_lo_que_ya_se_ve_en_para_vos(self):
        for clave in ('PARA_VOS', 'POPULAR', 'AAA'):
            self.articulo(clave)
        respuesta = self.pedir(
            populares=[('PARA_VOS', 99), ('POPULAR', 10)], para_vos={'PARA_VOS'})
        claves = [f['clave'] for f in respuesta.data['results']]
        self.assertEqual(claves, ['POPULAR', 'AAA', 'PARA_VOS'])

    def test_lo_que_sale_en_para_vos_real_no_esta_entre_los_elegidos(self):
        self.articulo('OFERTA', nombre='Oferta especial', oferta='S')
        self.articulo('POPULAR', nombre='Producto popular')
        self.articulo('OTRO', nombre='Otro producto')
        with mock.patch(LEER, return_value=[]), \
                mock.patch(NO_FISICOS, return_value=set()):
            para_vos = self.api.get('/api/sugerencias/para-vos/')
            self.assertEqual(para_vos.status_code, 200)
            self.assertEqual(
                [fila['articulo']['clave'] for fila in para_vos.data['results']],
                ['OFERTA'],
            )
            cache.clear()
            with mock.patch(POPULARES, return_value=[('POPULAR', 10), ('OTRO', 5)]):
                respuesta = self.api.get('/api/articulos/', {
                    'personalizado': 1, 'page_size': 100,
                })
        self.assertEqual(respuesta.status_code, 200)
        claves = [f['clave'] for f in respuesta.data['results']]
        self.assertEqual(set(claves[:2]), {'POPULAR', 'OTRO'})
        self.assertEqual(claves[-1], 'OFERTA')

    def test_si_para_vos_falla_sigue_sin_excluir(self):
        self.articulo('POPULAR')
        with mock.patch(POPULARES, return_value=[('POPULAR', 1)]), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(LEER, return_value=[]), \
                mock.patch(PARA_VOS, side_effect=Exception('caída')):
            with self.assertLogs('api.services.lista_personalizada', 'ERROR'):
                respuesta = self.api.get('/api/articulos/', {'personalizado': 1})
        self.assertEqual(respuesta.status_code, 200)

    def test_no_adelanta_no_visibles_ocultos_sin_stock_discontinuados_servicios_ni_otra_empresa(self):
        for i in range(60):
            self.articulo(f'BUENO{i:02d}')
        self.articulo('SINSTOCK', stock=0)
        self.articulo('DISCONT', discontinuado='S')
        self.articulo('SERVICIO')
        self.articulo('R000SERV')
        self.articulo('OCULTO')
        self.articulo('NO_VISIBLE', visible='N')
        self.articulo('OTRA_EMPRESA', empresa_id=settings.EMPRESA_ID + 1)
        ArticuloOculto.objects.create(tipo=ArticuloOculto.TIPO_EXACTA, patron='OCULTO')
        populares = [(f'BUENO{i:02d}', 100 - i) for i in range(60)]
        claves = self.claves(populares=populares, no_fisicos=('SERVICIO',))
        self.assertEqual(len(claves[:60]), 60)
        self.assertTrue(all(c.startswith('BUENO') for c in claves[:60]))
        for malo in ('NO_VISIBLE', 'OTRA_EMPRESA', 'OCULTO'):
            self.assertNotIn(malo, claves)
        for malo in ('SINSTOCK', 'DISCONT', 'SERVICIO', 'R000SERV'):
            self.assertNotIn(malo, claves[:60])
            self.assertIn(malo, claves)

    def test_destacados_van_primero(self):
        self.articulo('POP')
        destacado = self.articulo('DEST')
        self.articulo('OTRO')
        ArticuloDestacado.objects.create(articulo=destacado)
        claves = self.claves(populares=[('POP', 100), ('OTRO', 50)])
        self.assertEqual(claves[0], 'DEST')

    def test_usuario_sin_ficha_de_cliente(self):
        suelto = User.objects.create_user(username='suelto')
        self.api.force_authenticate(suelto)
        for clave in ('CLAVO', 'OTRO'):
            self.articulo(clave, nombre=clave)
        fila = Busqueda.objects.create(user=suelto, query='clavo')
        Busqueda.objects.filter(pk=fila.pk).update(timestamp=timezone.now() - timedelta(hours=1))
        with mock.patch(POPULARES, return_value=[('OTRO', 5)]), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(PARA_VOS, return_value=set()):
            respuesta = self.api.get('/api/articulos/', {'personalizado': 1, 'page_size': 100})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['results'][0]['clave'], 'CLAVO')

    def test_anonimo_no_entra(self):
        respuesta = APIClient().get('/api/articulos/', {'personalizado': 1})
        self.assertEqual(respuesta.status_code, 401)

    def test_personalizacion_con_error_devuelve_200_y_orden_actual(self):
        a = self.articulo('A')
        b = self.articulo('B')
        Favorito.objects.create(user=self.user, articulo=b)
        with mock.patch('api.services.lista_personalizada.claves_personalizadas',
                          side_effect=Exception('falla total')):
            with self.assertLogs('api', 'ERROR'):
                respuesta = self.api.get('/api/articulos/', {'personalizado': 1, 'page_size': 100})
        self.assertEqual(respuesta.status_code, 200)
        # Orden actual: destacados, favoritos, clave.
        self.assertEqual([f['clave'] for f in respuesta.data['results']], ['B', 'A'])

    def test_con_search_ordering_o_filtros_el_orden_es_el_de_hoy(self):
        a = self.articulo('A', nombre='Clavo', oferta='S', discontinuado='S')
        b = self.articulo('B', nombre='Clavo', oferta='S', discontinuado='S')
        self.articulo('C', nombre='Tornillo')
        Favorito.objects.create(user=self.user, articulo=b)
        pedido = Pedido.objects.create(user=self.user, estado='PENDIENTE', total=1)
        PedidoItem.objects.create(
            pedido=pedido, articulo=a, cantidad=1, precio_unitario=1, subtotal=1)
        self.buscar('clavo', timezone.now() - timedelta(hours=1))

        def claves_con(params):
            respuesta = self.pedir(params, populares=[('C', 100)])
            return [f['clave'] for f in respuesta.data['results']]

        for extra in (
            {'search': 'clavo'},
            {'ordering': 'clave'},
            {'favoritos': 1},
            {'pedidos_antes': 1},
            {'oferta': 1},
            {'discontinuados': 1},
        ):
            with self.subTest(extra=extra):
                esperado = claves_con({**extra, 'personalizado': 0})
                con_personalizado = claves_con({**extra, 'personalizado': 1})
                self.assertEqual(con_personalizado, esperado)

    def test_corte_valido_invalido_futuro_y_viejo(self):
        self.articulo('A')
        validos = {}
        import api.services.lista_personalizada as servicio

        def capturar(user, cliente, corte, filtrar=None, hoy=None):
            validos['corte'] = corte
            return []

        params_base = {'personalizado': 1}
        with mock.patch('api.services.lista_personalizada.claves_personalizadas',
                          side_effect=capturar), \
                mock.patch(PARA_VOS, return_value=set()), \
                mock.patch(POPULARES, return_value=[]), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(LEER, return_value=[]):
            ahora = timezone.now()
            bueno = (ahora - timedelta(hours=2)).isoformat()
            self.assertEqual(self.api.get('/api/articulos/', {**params_base, 'corte': bueno}).status_code, 200)
            self.assertEqual(validos['corte'].isoformat(), bueno)

            for malo in (
                'no-es-fecha',
                (ahora + timedelta(hours=1)).isoformat(),
                (ahora - timedelta(days=3)).isoformat(),
                (ahora - timedelta(hours=1)).replace(tzinfo=None).isoformat(),
                '',
            ):
                antes = timezone.now()
                self.assertEqual(
                    self.api.get('/api/articulos/', {**params_base, 'corte': malo}).status_code,
                    200,
                )
                despues = timezone.now()
                self.assertGreaterEqual(validos['corte'], antes)
                self.assertLessEqual(validos['corte'], despues)

    def test_solo_se_personaliza_en_list_y_no_en_detalle(self):
        self.articulo('A')
        self.buscar('a', timezone.now())
        with mock.patch('api.services.lista_personalizada.claves_personalizadas') as calcular:
            calcular.return_value = []
            self.assertEqual(self.api.get('/api/articulos/A/', {
                'personalizado': 1, 'corte': timezone.now().isoformat(),
            }).status_code, 200)
        calcular.assert_not_called()

    def test_fasa_caida_devuelve_200_con_lo_buscado_primero(self):
        self.articulo('CLAVO', nombre='Clavo')
        self.articulo('OTRO', nombre='Otro')
        self.buscar('clavo', timezone.now() - timedelta(hours=1))
        with mock.patch(POPULARES, side_effect=Exception('FASA caída')), \
                mock.patch(LEER, side_effect=Exception('FASA caída')), \
                mock.patch(NO_FISICOS, side_effect=Exception('FASA caída')), \
                mock.patch(PARA_VOS, return_value=set()):
            with self.assertLogs('api', 'ERROR'):
                respuesta = self.api.get('/api/articulos/', {'personalizado': 1, 'page_size': 100})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['results'][0]['clave'], 'CLAVO')

    def test_lista_vacia_ordena_por_clave_sin_case_en_el_order(self):
        self.articulo('C')
        self.articulo('A')
        b = self.articulo('B')
        Favorito.objects.create(user=self.user, articulo=b)
        with mock.patch('api.services.lista_personalizada.claves_personalizadas',
                          return_value=[]):
            with CaptureQueriesContext(connection) as contexto:
                respuesta = self.api.get('/api/articulos/', {
                    'personalizado': 1, 'page_size': 100,
                })
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([f['clave'] for f in respuesta.data['results']], ['A', 'B', 'C'])
        ordenes = [
            consulta['sql'].split('ORDER BY', 1)[1]
            for consulta in contexto.captured_queries
            if 'api_articulos' in consulta['sql'] and 'ORDER BY' in consulta['sql']
        ]
        self.assertTrue(ordenes)
        for orden in ordenes:
            self.assertNotIn('CASE', orden)
            self.assertIn('"clave" ASC', orden)

    # --- paginación y topes ---

    def test_paginacion_con_mismo_corte_muestra_cada_articulo_una_vez(self):
        for i in range(8):
            self.articulo(f'A{i:02d}')
        populares = [(f'A{i:02d}', 100 - i) for i in range(8)]
        corte = timezone.now().isoformat()

        vistos = []
        for pagina in range(1, 5):
            # Entre páginas cambia lo que hay en la base y se vacía la caché.
            self.buscar(f'A{pagina:02d}', timezone.now() + timedelta(seconds=1))
            cache.clear()
            respuesta = self.pedir({
                'personalizado': 1, 'page': pagina, 'page_size': 2, 'corte': corte,
            }, populares=populares)
            vistos.extend(f['clave'] for f in respuesta.data['results'])
        self.assertEqual(len(vistos), 8)
        self.assertEqual(set(vistos), {f'A{i:02d}' for i in range(8)})

    def test_paginacion_reabriendo_un_producto_entre_paginas(self):
        for i in range(8):
            self.articulo(f'A{i:02d}')
        abierto = Articulos.objects.get(clave='A03')
        apertura = self.abrir(abierto, timezone.now() - timedelta(hours=2))
        corte = timezone.now().isoformat()
        populares = [(f'A{i:02d}', 100 - i) for i in range(8) if i != 3]

        vistos = []
        for pagina in range(1, 5):
            if pagina > 1:
                # El cliente reabre el producto: cambian ultima_vez y veces.
                ProductoAbierto.objects.filter(pk=apertura.pk).update(
                    ultima_vez=timezone.now(), veces=5)
            cache.clear()
            respuesta = self.pedir({
                'personalizado': 1, 'page': pagina, 'page_size': 2, 'corte': corte,
            }, populares=populares)
            vistos.extend(f['clave'] for f in respuesta.data['results'])
        self.assertEqual(len(vistos), 8)
        self.assertEqual(set(vistos), {f'A{i:02d}' for i in range(8)})

    def test_tope_de_60_candidatos(self):
        for i in range(80):
            self.articulo(f'A{i:03d}')
        populares = [(f'A{i:03d}', 1000 - i) for i in range(80)]
        with mock.patch(POPULARES, return_value=populares), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(LEER, return_value=[]), \
                mock.patch(PARA_VOS, return_value=set()):
            claves = claves_personalizadas(
                self.user, self.cliente, timezone.now(), filtrar=excluir_ocultos_de_prueba,
            )
        self.assertEqual(len(claves), 60)
        self.assertEqual(len(set(claves)), 60)

    def test_tope_de_8_por_grupo_y_sin_nombres_repetidos(self):
        for i in range(12):
            self.articulo(f'G{i:02d}', grupo='G1', nombre=f'Nombre G{_letras(i)}')
        for i in range(4):
            self.articulo(f'H{i:02d}', grupo='G2', nombre=f'Nombre H{_letras(i)}')
        self.articulo('R1', grupo='G3', nombre='MISMO NOMBRE')
        self.articulo('R2', grupo='G3', nombre=' mismo   nombre ')
        populares = [(f'G{i:02d}', 100 - i) for i in range(12)] + \
            [(f'H{i:02d}', 50 - i) for i in range(4)] + [('R1', 40), ('R2', 30)]
        with mock.patch(POPULARES, return_value=populares), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(LEER, return_value=[]), \
                mock.patch(PARA_VOS, return_value=set()):
            claves = claves_personalizadas(
                self.user, self.cliente, timezone.now(), filtrar=excluir_ocultos_de_prueba,
            )
        self.assertLessEqual(sum(1 for c in claves if c.startswith('G')), 8)
        self.assertEqual(len([c for c in claves if c.startswith('R')]), 1)
        nombres = [Articulos.objects.get(clave=c).nombre for c in claves]
        normalizados = [' '.join(n.split()).upper() for n in nombres]
        self.assertEqual(len(normalizados), len(set(normalizados)))

    def test_hasta_dos_por_familia_y_familia_vacia_no_cuenta(self):
        for i in range(5):
            self.articulo(f'CH{i:02d}', nombre=f'CHAPA CANAL.CINCA.{1000 + i} C-27')
        for clave in ('OTRO1', 'OTRO2', 'OTRO3'):
            self.articulo(clave, nombre=f'Producto {clave}')
        for clave in ('NUM1', 'NUM2', 'NUM3'):
            self.articulo(clave, nombre=f'{100 + int(clave[-1])}')
        populares = [(f'CH{i:02d}', 100 - i) for i in range(5)] + \
            [('OTRO1', 50), ('OTRO2', 40), ('OTRO3', 30)] + \
            [('NUM1', 20), ('NUM2', 10), ('NUM3', 5)]
        with mock.patch(POPULARES, return_value=populares), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(LEER, return_value=[]), \
                mock.patch(PARA_VOS, return_value=set()):
            claves = claves_personalizadas(
                self.user, self.cliente, timezone.now(), filtrar=excluir_ocultos_de_prueba,
            )
        self.assertEqual(
            sum(1 for c in claves if c.startswith('CH')), MAXIMO_POR_FAMILIA)
        self.assertEqual(
            len([c for c in claves if c.startswith('NUM')]), 3)

    def test_todo_vacio_ordena_por_clave(self):
        for clave in ('C', 'A', 'B'):
            self.articulo(clave)
        self.assertEqual(self.claves(), ['A', 'B', 'C'])

    def test_menos_de_60_candidatos(self):
        for clave in ('A', 'B'):
            self.articulo(clave)
        claves = self.claves(populares=[('A', 5), ('B', 2)])
        self.assertEqual(len(claves), 2)
        self.assertEqual(set(claves), {'A', 'B'})

    def test_no_usa_busquedas_ni_aperturas_de_otro_usuario(self):
        a = self.articulo('A')
        self.articulo('B')
        otro = User.objects.create_user(username='otro')
        otro_cliente = self._cliente(otro, '20002')
        fila = Busqueda.objects.create(user=otro, query='a')
        Busqueda.objects.filter(pk=fila.pk).update(timestamp=timezone.now() - timedelta(hours=1))
        ProductoAbierto.objects.create(
            usuario=otro, cliente=otro_cliente, articulo=a, tipo='detalle',
            fecha=HOY, veces=5, primera_vez=timezone.now(), ultima_vez=timezone.now())

        with mock.patch(POPULARES, return_value=[]), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(LEER, return_value=[]), \
                mock.patch(PARA_VOS, return_value=set()):
            self.assertEqual(claves_personalizadas(
                self.user, self.cliente, timezone.now(), filtrar=excluir_ocultos_de_prueba,
            ), [])

        self.abrir(self.articulo('C'), timezone.now(), veces=1)
        with mock.patch(POPULARES, return_value=[]), \
                mock.patch(NO_FISICOS, return_value=set()), \
                mock.patch(LEER, return_value=[]), \
                mock.patch(PARA_VOS, return_value=set()):
            self.assertEqual(claves_personalizadas(
                self.user, self.cliente, timezone.now(), filtrar=excluir_ocultos_de_prueba,
            ), ['C'])

    def test_cantidad_de_consultas_constante(self):
        articulos = [self.articulo(f'A{i:02d}') for i in range(40)]
        corte = timezone.now()
        cache.clear()
        self.buscar('producto A fin', corte - timedelta(days=5))
        self.abrir(articulos[0], corte - timedelta(days=4))

        def medir():
            cache.clear()
            with mock.patch(POPULARES, return_value=[('A00', 10)]), \
                    mock.patch(LEER, return_value=[]), \
                    mock.patch(NO_FISICOS, return_value=set()), \
                    mock.patch(PARA_VOS, return_value=set()):
                with CaptureQueriesContext(connection) as contexto:
                    respuesta = self.api.get('/api/articulos/', {
                        'personalizado': 1, 'page_size': 2, 'corte': corte.isoformat(),
                    })
            self.assertEqual(respuesta.status_code, 200)
            return len(contexto)

        con_una = medir()
        for i in range(1, 30):
            self.buscar(
                f'producto {_letras(i)} fin',
                corte - timedelta(days=5) + timedelta(minutes=i),
            )
        con_30_busquedas = medir()
        for i in range(1, 30):
            self.abrir(
                articulos[i],
                corte - timedelta(days=4) + timedelta(minutes=i),
            )
        con_30_aperturas = medir()
        self.assertEqual(con_una, con_30_busquedas)
        self.assertEqual(con_una, con_30_aperturas)


def excluir_ocultos_de_prueba(queryset):
    from api.views import excluir_ocultos
    return excluir_ocultos(queryset)
