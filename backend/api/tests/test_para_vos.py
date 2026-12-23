"""Sugerencias "Para vos": afines, ofertas y combinación con reposición."""
from datetime import datetime, time, timedelta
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
    ArticuloOculto, Articulos, Cliente, FormaPago, Localidades, Pedido, PedidoItem,
)
from api.services.reposicion import (
    CACHE_SEGUNDOS, CACHE_SEGUNDOS_ERROR, claves_no_fisicas, es_no_fisico, pedido_posterior,
)
from api.services.para_vos import (
    SQL_RELACIONADOS, _grupos_comprados, calcular_afines, combinar, ordenar_ofertas, sugerencias_para_vos,
)

HOY = timezone.localdate()
LEER = 'api.services.reposicion.leer_compras'
RELACIONADOS = 'api.services.para_vos.leer_relacionados_para_vos'
NO_FISICOS = 'api.services.reposicion.leer_no_fisicos'


def _cada(clave, dias, hasta, veces=4, cantidad=10):
    """Compras de ``clave`` cada ``dias``; la última fue hace ``hasta`` días."""
    return [(clave, HOY - timedelta(days=hasta + dias * i), Decimal(cantidad)) for i in range(veces)]


class CalcularAfinesTests(SimpleTestCase):
    def test_suma_aportes_y_elige_el_origen_que_mas_aporta(self):
        habituales = [{'clave': 'A', 'compras': 4}, {'clave': 'B', 'compras': 9}]
        relacionados = [('A', 'X', 1), ('B', 'X', 1), ('A', 'Y', 2)]
        afines = calcular_afines(relacionados, habituales, set())
        # X: 1*2 + 1*3 = 5; Y: 2*2 = 4.
        self.assertEqual([(a['clave'], a['porque']) for a in afines], [('X', 'B'), ('Y', 'A')])

    def test_no_ofrece_lo_comprado_y_normaliza_claves_y_score(self):
        habituales = [{'clave': 'A ', 'compras': 1}]
        relacionados = [(' A', ' X ', None), ('A', ' Y', Decimal('2.5')), ('A', 'YA', 5)]
        afines = calcular_afines(relacionados, habituales, {'YA'})
        self.assertEqual([(a['clave'], a['porque']) for a in afines], [('Y', 'A'), ('X', 'A')])


class OrdenarOfertasTests(SimpleTestCase):
    def test_prefiere_grupos_que_compra_y_no_cuenta_grupo_vacio(self):
        ofertas = [{'clave': 'A', 'grupo': ''}, {'clave': 'B', 'grupo': '010'}, {'clave': 'C', 'grupo': '020'}]
        orden = ordenar_ofertas(ofertas, {'010', ''}, '10001', HOY)
        self.assertEqual(orden[0]['clave'], 'B')
        self.assertEqual({o['clave'] for o in orden[1:]}, {'A', 'C'})

    def test_estable_en_el_dia_y_distinto_al_siguiente_y_por_cliente(self):
        ofertas = [{'clave': f'{i:02d}', 'grupo': ''} for i in range(10)]
        claves = lambda dia, cliente: [o['clave'] for o in ordenar_ofertas(ofertas, set(), cliente, dia)]
        self.assertEqual(claves(HOY, '10001'), claves(HOY, '10001'))
        self.assertNotEqual(claves(HOY, '10001'), claves(HOY + timedelta(days=1), '10001'))
        self.assertNotEqual(claves(HOY, '10001'), claves(HOY, '20002'))

    def test_una_sola_por_nombre_sin_espacios_de_mas_ni_mayusculas(self):
        ofertas = [
            {'clave': 'A1', 'grupo': '', 'nombre': 'CHAPA T101 (OFERTA)'},
            {'clave': 'A2', 'grupo': '', 'nombre': ' chapa   t101 (oferta) '},
            {'clave': 'B', 'grupo': '', 'nombre': 'OTRA'},
        ]
        claves = [o['clave'] for o in ordenar_ofertas(ofertas, set(), '10001', HOY)]
        self.assertEqual(len(claves), 2)
        self.assertIn('B', claves)
        self.assertEqual(len({'A1', 'A2'} & set(claves)), 1)

    def test_hasta_dos_por_grupo_y_el_resto_despues(self):
        ofertas = [{'clave': f'G1-{i}', 'grupo': 'G1', 'nombre': f'N{i}'} for i in range(4)] + \
            [{'clave': f'G2-{i}', 'grupo': 'G2', 'nombre': f'M{i}'} for i in range(2)]
        orden = ordenar_ofertas(ofertas, set(), '10001', HOY)
        self.assertEqual(len(orden), 6)
        self.assertEqual(len({o['clave'] for o in orden}), 6)
        self.assertEqual([o['grupo'] for o in orden[:4]].count('G1'), 2)
        self.assertEqual([o['grupo'] for o in orden[:4]].count('G2'), 2)
        self.assertEqual([o['grupo'] for o in orden[4:]], ['G1', 'G1'])


class CombinarTests(SimpleTestCase):
    def test_orden_y_topes_sin_huecos(self):
        reposicion = [f'R{i}' for i in range(10)]
        afines = [f'A{i}' for i in range(6)]
        ofertas = [f'O{i}' for i in range(10)]
        self.assertEqual(
            combinar(reposicion, afines, ofertas),
            ['R0', 'R1', 'A0', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7', 'A1', 'A2', 'A3'])
        # Si falta un tipo no queda hueco y las ofertas completan hasta 6.
        self.assertEqual(combinar(reposicion[:3], [], ofertas), ['R0', 'R1', 'R2', 'O0', 'O1', 'O2'])
        # Con 8 de reposición y 1 afín ya no entran ofertas.
        self.assertEqual(combinar(reposicion[:8], afines[:1], ofertas),
                         ['R0', 'R1', 'A0', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7'])

    def test_la_consulta_de_relacionados_limita_el_tiempo(self):
        self.assertIn('MAX_EXECUTION_TIME', SQL_RELACIONADOS)
        self.assertIn('ventas_juntas >= %s', SQL_RELACIONADOS)


class PedidoPosteriorTests(SimpleTestCase):
    def test_solo_cuenta_un_pedido_igual_o_posterior_a_la_ultima_compra(self):
        from datetime import date
        ultima = date(2026, 12, 1)
        self.assertFalse(pedido_posterior({}, 'A', ultima))
        self.assertFalse(pedido_posterior({'A': [date(2026, 11, 30)]}, 'A', ultima))
        self.assertTrue(pedido_posterior({'A': [ultima]}, 'A', ultima))
        self.assertTrue(pedido_posterior({'A': [date(2026, 12, 2)]}, 'A', ultima))
        self.assertFalse(pedido_posterior({'A': [date(2026, 12, 2)]}, 'B', ultima))


class ParaVosApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.localidad = Localidades.objects.create(codigo='8899', nombre='Localidad')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado', descuento=0, punitorio=0)
        self.user = User.objects.create_user(username='cliente')
        self.cliente = Cliente.objects.create(
            user=self.user, numero_cliente='10001', nombre='Cliente', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago, tipo_responsable_iva='C')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def articulo(self, clave, **extra):
        datos = dict(
            nombre=f'Producto {clave}', unidad='UN', peso=1, pblret1=10, pblrep1=10, pblret4=10,
            pblrep4=10, ultact=timezone.localdate(), visible='S', descripcion='d', stock=1000,
            empresa_id=settings.EMPRESA_ID)
        return Articulos.objects.create(clave=clave, **{**datos, **extra})

    def otro_cliente(self, numero):
        user = User.objects.create_user(username=f'cliente{numero}')
        return Cliente.objects.create(
            user=user, numero_cliente=numero, nombre=f'Cliente {numero}', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago, tipo_responsable_iva='C')

    def para_vos(self, compras=(), relacionados=(), no_fisicos=()):
        with mock.patch(LEER, return_value=list(compras)), \
                mock.patch(RELACIONADOS, return_value=list(relacionados)) as rel, \
                mock.patch(NO_FISICOS, return_value=set(no_fisicos)):
            respuesta = self.api.get('/api/sugerencias/para-vos/')
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.data['results'], rel

    def test_exige_sesion(self):
        self.assertEqual(APIClient().get('/api/sugerencias/para-vos/').status_code, 401)

    def test_usuario_sin_cliente(self):
        self.api.force_authenticate(User.objects.create_user('suelto'))
        self.assertEqual(self.api.get('/api/sugerencias/para-vos/').data, {'results': []})

    def test_cliente_con_reposicion(self):
        self.articulo('A')
        filas, _ = self.para_vos(_cada('A', 30, 38))
        self.assertEqual(len(filas), 1)
        fila = filas[0]
        self.assertEqual(
            (fila['articulo']['clave'], fila['motivo'], fila['cantidad'], fila['cada_dias'], fila['dias_desde']),
            ('A', 'reposicion', 10, 30, 38))
        self.assertTrue(fila['ultima_compra'])

    def test_solo_afines(self):
        self.articulo('A')
        self.articulo('B')
        filas, _ = self.para_vos([('A', HOY - timedelta(days=5), Decimal(2))], [('A', 'B', 10)])
        self.assertEqual(
            [(f['articulo']['clave'], f['motivo'], f['porque']) for f in filas],
            [('B', 'afin', 'Producto A')])

    def test_solo_ofertas(self):
        self.articulo('OF', oferta='S', vencimiento_oferta=HOY + timedelta(days=5))
        filas, _ = self.para_vos()
        self.assertEqual(
            [(f['articulo']['clave'], f['motivo'], f['cantidad'], f['vencimiento_oferta']) for f in filas],
            [('OF', 'oferta', 1, (HOY + timedelta(days=5)).isoformat())])

    def test_sin_compras_ni_ofertas(self):
        filas, _ = self.para_vos()
        self.assertEqual(filas, [])

    def test_orden_y_topes(self):
        reposicion = [f'R{i}' for i in range(10)]
        for clave in reposicion:
            self.articulo(clave)
        afines = [f'A{i}' for i in range(6)]
        for clave in afines:
            self.articulo(clave)
        compras = [c for clave in reposicion for c in _cada(clave, 30, 38)] + \
            [('Z', HOY - timedelta(days=5), Decimal(1))]
        relacionados = [('Z', clave, 60 - i) for i, clave in enumerate(afines)]
        filas, _ = self.para_vos(compras, relacionados)
        self.assertEqual(
            [(f['articulo']['clave'], f['motivo']) for f in filas],
            [('R0', 'reposicion'), ('R1', 'reposicion'), ('A0', 'afin'),
             ('R2', 'reposicion'), ('R3', 'reposicion'), ('R4', 'reposicion'),
             ('R5', 'reposicion'), ('R6', 'reposicion'), ('R7', 'reposicion'),
             ('A1', 'afin'), ('A2', 'afin'), ('A3', 'afin')])

    def test_ofertas_completan_hasta_seis(self):
        self.articulo('A')
        for i in range(8):
            self.articulo(f'OF{i}', oferta='S')
        filas, _ = self.para_vos(_cada('A', 30, 38))
        self.assertEqual(len(filas), 6)
        self.assertEqual([f['motivo'] for f in filas[:1]], ['reposicion'])
        self.assertEqual([f['motivo'] for f in filas[1:]], ['oferta'] * 5)

    def test_sin_repetidos_entre_motivos(self):
        self.articulo('A', oferta='S')
        self.articulo('C')
        filas, _ = self.para_vos(
            _cada('A', 30, 38) + [('C', HOY - timedelta(days=5), Decimal(1))], [('C', 'A', 10)])
        self.assertEqual([(f['articulo']['clave'], f['motivo']) for f in filas], [('A', 'reposicion')])

    def test_no_ofrece_como_afin_lo_que_ya_compro(self):
        self.articulo('A')
        self.articulo('B')
        filas, _ = self.para_vos(
            [('A', HOY - timedelta(days=5), Decimal(1)), ('B', HOY - timedelta(days=6), Decimal(1))],
            [('A', 'B', 99)])
        self.assertEqual(filas, [])

    def test_no_ofrece_lo_pedido_hace_poco_por_ningun_motivo(self):
        a, b = self.articulo('A'), self.articulo('B')
        oferta = self.articulo('OF', oferta='S')
        pedido = Pedido.objects.create(user=self.user, estado='PENDIENTE', total=1)
        for articulo in (a, b, oferta):
            PedidoItem.objects.create(pedido=pedido, articulo=articulo, cantidad=1, precio_unitario=1)
        filas, _ = self.para_vos(
            _cada('A', 30, 38) + [('C', HOY - timedelta(days=5), Decimal(1))], [('C', 'B', 9)])
        self.assertEqual(filas, [])

    def test_un_pedido_cancelado_no_excluye(self):
        a = self.articulo('A')
        pedido = Pedido.objects.create(user=self.user, estado='CANCELADO', total=1)
        PedidoItem.objects.create(pedido=pedido, articulo=a, cantidad=1, precio_unitario=1)
        filas, _ = self.para_vos(_cada('A', 30, 38))
        self.assertEqual([f['articulo']['clave'] for f in filas], ['A'])

    def test_no_ofrece_afines_que_no_se_pueden_pedir(self):
        self.articulo('C')
        malos = {
            'NOVISIBLE': {'visible': 'N'},
            'SINSTOCK': {'stock': 0},
            'EFECTIVO0': {'stock_efectivo': 0},
            'DISCONT': {'discontinuado': 'S'},
            'OTRAEMP': {'empresa_id': settings.EMPRESA_ID + 1},
        }
        for clave, extra in malos.items():
            self.articulo(clave, **extra)
        self.articulo('OCULTO')
        ArticuloOculto.objects.create(tipo=ArticuloOculto.TIPO_EXACTA, patron='OCULTO')
        relacionados = [('C', clave, 10) for clave in (*malos, 'OCULTO')]
        filas, _ = self.para_vos([('C', HOY - timedelta(days=5), Decimal(1))], relacionados)
        self.assertEqual(filas, [])

    def test_ofertas_vencidas_o_invalidas_no_se_ofrecen(self):
        self.articulo('VENCIDA', oferta='S', vencimiento_oferta=HOY - timedelta(days=1))
        self.articulo('HOY', oferta='S', vencimiento_oferta=HOY)
        self.articulo('SINVENCE', oferta='S')
        self.articulo('NOOFERTA')
        self.articulo('SINSTOCK', oferta='S', stock=0)
        self.articulo('OCULTA', oferta='S')
        ArticuloOculto.objects.create(tipo=ArticuloOculto.TIPO_EXACTA, patron='OCULTA')
        filas, _ = self.para_vos()
        self.assertEqual(sorted(f['articulo']['clave'] for f in filas), ['HOY', 'SINVENCE'])

    def test_porque_es_el_origen_que_mas_aporta(self):
        for clave in ('A', 'B', 'X'):
            self.articulo(clave)
        compras = _cada('A', 30, 5) + [('B', HOY - timedelta(days=5), Decimal(1))]
        filas, _ = self.para_vos(compras, [('A', 'X', 1), ('B', 'X', 1)])
        self.assertEqual([(f['articulo']['clave'], f['porque']) for f in filas], [('X', 'Producto A')])

    def test_porque_usa_el_nombre_del_origen_aunque_no_este_visible(self):
        self.articulo('O', visible='N')
        self.articulo('X')
        filas, _ = self.para_vos([('O', HOY - timedelta(days=5), Decimal(1))], [('O', 'X', 5)])
        self.assertEqual(filas[0]['porque'], 'Producto O')

    def test_porque_vacio_si_el_origen_no_existe(self):
        self.articulo('X')
        filas, _ = self.para_vos([('NOEXISTE', HOY - timedelta(days=5), Decimal(1))], [('NOEXISTE', 'X', 5)])
        self.assertEqual(filas[0]['porque'], '')

    def test_una_sola_lectura_de_compras_entre_para_vos_y_reposicion(self):
        self.articulo('A')
        with mock.patch(LEER, return_value=_cada('A', 30, 38)) as leer, \
                mock.patch(RELACIONADOS, return_value=[]):
            self.assertEqual(self.api.get('/api/sugerencias/para-vos/').status_code, 200)
            self.assertEqual(self.api.get('/api/sugerencias/reposicion/').status_code, 200)
        self.assertEqual(leer.call_count, 1)

    def test_si_fasa_falla_ofrece_ofertas_igual(self):
        self.articulo('OF', oferta='S')
        with mock.patch(LEER, side_effect=Exception('caída')), \
                self.assertLogs('api.services.reposicion', 'ERROR'):
            respuesta = self.api.get('/api/sugerencias/para-vos/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            [(f['articulo']['clave'], f['motivo']) for f in respuesta.data['results']],
            [('OF', 'oferta')])

    def test_consulta_relacionados_una_sola_vez_con_los_veinte_mas_comprados(self):
        for i in range(25):
            self.articulo(f'P{i:02d}')
        compras = [c for i in range(25) for c in _cada(f'P{i:02d}', 30, 5, veces=1 + i)]
        _, rel = self.para_vos(compras, [])
        self.assertEqual(rel.call_count, 1)
        claves = rel.call_args.args[0]
        self.assertEqual(len(claves), 20)
        self.assertEqual(claves[0], 'P24')

    def test_consultas_a_la_base_constantes(self):
        self.articulo('NUEVO')
        chico = self.otro_cliente('20002')
        grande = self.otro_cliente('30003')
        for i in range(30):
            self.articulo(f'G{i:02d}')

        def contar(cliente, compras):
            cache.clear()
            with mock.patch(LEER, return_value=compras), \
                    mock.patch(RELACIONADOS, side_effect=lambda claves: [(claves[0], 'NUEVO', 1)]):
                with CaptureQueriesContext(connection) as contexto:
                    sugerencias_para_vos(cliente)
            return len(contexto)

        pocas = contar(chico, [('G00', HOY - timedelta(days=5), Decimal(1))])
        muchas = contar(grande, [c for i in range(30) for c in _cada(f'G{i:02d}', 30, 5, veces=3)])
        self.assertEqual(pocas, muchas)
        self.assertLessEqual(pocas, 10)

    def pedido_de(self, articulo, dias):
        pedido = Pedido.objects.create(user=self.user, estado='PENDIENTE', total=1)
        PedidoItem.objects.create(pedido=pedido, articulo=articulo, cantidad=1, precio_unitario=1)
        fecha = timezone.make_aware(datetime.combine(HOY - timedelta(days=dias), time(12, 0)))
        Pedido.objects.filter(pk=pedido.pk).update(fecha_creacion=fecha)

    def test_reposicion_se_ofrece_si_el_pedido_es_anterior_a_la_ultima_compra(self):
        self.pedido_de(self.articulo('A'), 28)
        # Facturado hace 27 días y ciclo de 25: toca reponer; el pedido es viejo.
        filas, _ = self.para_vos(_cada('A', 25, 27))
        self.assertEqual([(f['articulo']['clave'], f['motivo']) for f in filas], [('A', 'reposicion')])

    def test_reposicion_no_se_ofrece_si_el_pedido_es_igual_o_posterior_a_la_compra(self):
        a = self.articulo('A')
        for dias in (26, 27):
            PedidoItem.objects.all().delete()
            Pedido.objects.all().delete()
            self.pedido_de(a, dias)
            filas, _ = self.para_vos(_cada('A', 25, 27))
            self.assertEqual(filas, [], dias)

    def test_no_ofrece_servicios_ni_los_usa_como_origen(self):
        self.articulo('SERVICIO', oferta='S')
        self.articulo('R000FOO', oferta='S')
        self.articulo('B')
        self.articulo('FIS')
        compras = (_cada('SERVICIO', 30, 5) + _cada('R000FOO', 30, 5)
                   + [('FIS', HOY - timedelta(days=5), Decimal(1))])
        relacionados = [('SERVICIO', 'B', 10), ('R000FOO', 'B', 10), ('FIS', 'B', 10)]
        filas, _ = self.para_vos(compras, relacionados, no_fisicos={'SERVICIO'})
        self.assertEqual(
            [(f['articulo']['clave'], f['motivo'], f.get('porque')) for f in filas],
            [('B', 'afin', 'Producto FIS')])

    def test_los_servicios_no_definen_grupos_comprados(self):
        self.articulo('SERVICIO', grupo='G1')
        self.articulo('FIS', grupo='G2')
        with mock.patch(NO_FISICOS, return_value={'SERVICIO'}):
            self.assertEqual(
                _grupos_comprados([{'clave': 'SERVICIO'}, {'clave': 'FIS'}]), {'G2'})

    def test_reposicion_y_relacionados_tampoco_ofrecen_servicios(self):
        for clave in ('SERVICIO', 'R000FOO', 'FIS'):
            self.articulo(clave)
        with mock.patch(LEER, return_value=_cada('SERVICIO', 30, 38) + _cada('FIS', 30, 38)), \
                mock.patch('api.services.reposicion.leer_relacionados',
                           return_value=['SERVICIO', 'R000FOO', 'FIS']), \
                mock.patch(NO_FISICOS, return_value={'SERVICIO'}):
            reposicion = self.api.get('/api/sugerencias/reposicion/')
            relacionados = self.api.get('/api/sugerencias/relacionados/', {'clave': 'X'})
        self.assertEqual([f['articulo']['clave'] for f in reposicion.data['results']], ['FIS'])
        self.assertEqual([f['articulo']['clave'] for f in relacionados.data['results']], ['FIS'])

    def test_los_servicios_no_ocupan_lugar_entre_los_veinte_habitos(self):
        for i in range(20):
            self.articulo(f'P{i:02d}')
        compras = _cada('SERVICIO', 30, 5, veces=50) + \
            [c for i in range(20) for c in _cada(f'P{i:02d}', 30, 5, veces=1 + i)]
        _, rel = self.para_vos(compras, [], no_fisicos={'SERVICIO'})
        claves = rel.call_args.args[0]
        self.assertEqual(len(claves), 20)
        self.assertNotIn('SERVICIO', claves)
        self.assertEqual(claves[0], 'P19')

    def test_los_no_fisicos_se_cachean_y_si_fasa_falla_sigue_el_prefijo(self):
        with mock.patch(NO_FISICOS, return_value={'S'}) as leer:
            self.assertEqual(claves_no_fisicas(), {'S'})
            self.assertEqual(claves_no_fisicas(), {'S'})
        self.assertEqual(leer.call_count, 1)

        cache.clear()
        with mock.patch(NO_FISICOS, side_effect=Exception('caída')), \
                mock.patch('api.services.reposicion.cache.set') as guardar, \
                self.assertLogs('api.services.reposicion', 'ERROR'):
            self.assertEqual(claves_no_fisicas(), set())
        self.assertEqual(guardar.call_args.args[2], CACHE_SEGUNDOS_ERROR)
        self.assertTrue(es_no_fisico('R000X'))
        self.assertFalse(es_no_fisico('S'))

        cache.clear()
        with mock.patch(NO_FISICOS, return_value={'S'}), \
                mock.patch('api.services.reposicion.cache.set') as guardar:
            claves_no_fisicas()
        self.assertEqual(guardar.call_args.args[2], CACHE_SEGUNDOS)

    def test_ofertas_repetidas_por_nombre_se_ofrecen_una_vez(self):
        self.articulo('O1', oferta='S', nombre='CHAPA T101')
        self.articulo('O2', oferta='S', nombre=' chapa   t101 ')
        self.articulo('O3', oferta='S', nombre='OTRA')
        filas, _ = self.para_vos()
        self.assertEqual(len(filas), 2)
        self.assertEqual(
            len({' '.join(f['articulo']['nombre'].split()).upper() for f in filas}), 2)

    def test_oferta_repetida_se_ofrece_si_alguna_clave_tiene_stock(self):
        # Mismo nombre en tres claves, pero solo una se puede pedir.
        self.articulo('SIN1', oferta='S', nombre='CHAPA T101', stock=0)
        self.articulo('SIN2', oferta='S', nombre=' chapa   t101 ', stock=0)
        self.articulo('CON', oferta='S', nombre='Chapa  T101')
        with mock.patch(LEER, return_value=[]), mock.patch(NO_FISICOS, return_value=set()):
            # El orden por hash cambia cada día: se prueba una semana entera.
            for dias in range(7):
                filas = sugerencias_para_vos(self.cliente, hoy=HOY + timedelta(days=dias))
                self.assertEqual([a.clave for a, _ in filas], ['CON'], dias)

    def test_afines_no_repiten_nombre(self):
        self.articulo('A')
        self.articulo('X1')
        self.articulo('X2', nombre='Producto X1')
        filas, _ = self.para_vos(
            [('A', HOY - timedelta(days=5), Decimal(1))], [('A', 'X1', 10), ('A', 'X2', 9)])
        self.assertEqual([f['articulo']['clave'] for f in filas], ['X1'])

    def test_afin_y_oferta_no_repiten_nombre_de_lo_ya_incluido(self):
        self.articulo('A', nombre='MISMO')
        self.articulo('X', nombre='MISMO')
        self.articulo('O', nombre='MISMO', oferta='S')
        filas, _ = self.para_vos(
            _cada('A', 30, 38) + [('C', HOY - timedelta(days=5), Decimal(1))], [('C', 'X', 10)])
        self.assertEqual([(f['articulo']['clave'], f['motivo']) for f in filas], [('A', 'reposicion')])

    def test_reposicion_no_se_toca_aunque_repita_nombre(self):
        self.articulo('A', nombre='MISMO')
        self.articulo('B', nombre='MISMO')
        filas, _ = self.para_vos(_cada('A', 30, 38) + _cada('B', 30, 38))
        self.assertEqual(sorted(f['articulo']['clave'] for f in filas), ['A', 'B'])
