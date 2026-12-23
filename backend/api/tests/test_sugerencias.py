"""Sugerencias de compra: reposición, relacionados y registro de lo agregado."""
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    ArticuloOculto, Articulos, Cliente, Favorito, FormaPago, Localidades, Pedido, PedidoItem,
    SugerenciaAgregada,
)
from api.services.reposicion import calcular_reposicion

HOY = date(2026, 12, 22)
LEER = 'api.services.reposicion.leer_compras'
RELACIONADOS = 'api.services.reposicion.leer_relacionados'


def _cada(clave, dias, hasta, veces=4, cantidad=10, hoy=HOY):
    """Compras de ``clave`` cada ``dias``; la última fue hace ``hasta`` días."""
    return [(clave, hoy - timedelta(days=hasta + dias * i), Decimal(cantidad)) for i in range(veces)]


class CalcularReposicionTests(SimpleTestCase):
    def claves(self, compras):
        return [c['clave'] for c in calcular_reposicion(compras, HOY)]

    def test_ofrece_lo_que_ya_toca_con_su_cantidad_habitual(self):
        dato, = calcular_reposicion(_cada('A', 30, 38, cantidad=25), HOY)
        self.assertEqual(
            (dato['clave'], dato['cada_dias'], dato['dias_desde'], dato['cantidad'], dato['compras']),
            ('A', 30, 38, Decimal(25), 4))

    def test_no_ofrece_antes_de_tiempo_ni_lo_abandonado(self):
        self.assertEqual(self.claves(_cada('A', 30, 23)), [])
        self.assertEqual(self.claves(_cada('A', 30, 24)), ['A'])
        self.assertEqual(self.claves(_cada('A', 30, 120)), ['A'])
        self.assertEqual(self.claves(_cada('A', 30, 121)), [])

    def test_necesita_tres_compras_y_une_entregas_partidas(self):
        self.assertEqual(self.claves(_cada('A', 30, 38, veces=2)), [])
        # Tres facturas en tres días seguidos son una sola compra.
        self.assertEqual(self.claves(_cada('A', 1, 38, veces=3)), [])

    def test_primero_lo_mas_comprado_e_ignora_fechas_futuras(self):
        compras = _cada('POCO', 30, 38, veces=3) + _cada('MUCHO', 30, 38, veces=8)
        compras.append(('MUCHO', HOY + timedelta(days=3), Decimal(1)))
        self.assertEqual(self.claves(compras), ['MUCHO', 'POCO'])

    def test_la_cantidad_es_una_que_realmente_llevo(self):
        compras = [('A', HOY - timedelta(days=30 * i + 38), Decimal(q)) for i, q in enumerate([1, 2, 5, 100])]
        self.assertEqual(calcular_reposicion(compras, HOY)[0]['cantidad'], Decimal(2))


class SugerenciasApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.hoy = timezone.localdate()
        localidad = Localidades.objects.create(codigo='8899', nombre='Localidad')
        pago = FormaPago.objects.create(id='00', nombre='Contado', descuento=0, punitorio=0)
        self.user = User.objects.create_user(username='cliente')
        self.cliente = Cliente.objects.create(
            user=self.user, numero_cliente='10001', nombre='Cliente', lista_precio='1',
            codigo_localidad=localidad, condicion_pago=pago, tipo_responsable_iva='C')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def articulo(self, clave, **extra):
        datos = dict(
            nombre=f'Producto {clave}', unidad='UN', peso=1, pblret1=10, pblrep1=10, pblret4=10,
            pblrep4=10, ultact=date.today(), visible='S', descripcion='d', stock=1000,
            empresa_id=settings.EMPRESA_ID)
        return Articulos.objects.create(clave=clave, **{**datos, **extra})

    def reponer(self, compras):
        with mock.patch(LEER, return_value=compras) as leer:
            respuesta = self.api.get('/api/sugerencias/reposicion/')
        self.assertEqual(respuesta.status_code, 200)
        return {f['articulo']['clave']: f for f in respuesta.data['results']}, leer

    def compras(self, *claves, cantidad=10):
        return [c for clave in claves for c in _cada(clave, 30, 38, cantidad=cantidad, hoy=self.hoy)]

    def test_exige_sesion(self):
        for url in ('reposicion/', 'relacionados/?clave=A'):
            self.assertEqual(APIClient().get(f'/api/sugerencias/{url}').status_code, 401)
        self.assertEqual(APIClient().post('/api/sugerencias/agregada/', {}).status_code, 401)

    def test_usa_solo_las_compras_del_cliente_de_la_sesion(self):
        self.articulo('A')
        filas, leer = self.reponer(self.compras('A'))
        self.assertEqual(leer.call_args.args[0], '10001')
        self.assertEqual((filas['A']['cantidad'], filas['A']['cada_dias'], filas['A']['dias_desde']), (10, 30, 38))

    def test_no_ofrece_lo_que_no_se_puede_pedir(self):
        self.articulo('BIEN')
        self.articulo('NOVISIBLE', visible='N')
        self.articulo('SINSTOCK', stock=0)
        self.articulo('EFECTIVO0', stock_efectivo=0)
        self.articulo('DISCONT', discontinuado='S')
        self.articulo('OTRAEMP', empresa_id=settings.EMPRESA_ID + 1)
        self.articulo('OCULTO')
        ArticuloOculto.objects.create(tipo=ArticuloOculto.TIPO_EXACTA, patron='OCULTO')
        filas, _ = self.reponer(self.compras(
            'BIEN', 'NOVISIBLE', 'SINSTOCK', 'EFECTIVO0', 'DISCONT', 'OTRAEMP', 'OCULTO', 'NOEXISTE'))
        self.assertEqual(list(filas), ['BIEN'])

    def test_cantidad_segun_stock_y_cajas_completas(self):
        self.articulo('POCO', stock=4)
        self.articulo('PISO', campoa1='A', mts2=Decimal('1.44'), stock=3)
        filas, _ = self.reponer(self.compras('POCO', 'PISO'))
        self.assertEqual(filas['POCO']['cantidad'], 4)
        self.assertAlmostEqual(filas['PISO']['cantidad'], 10.08)

    def test_no_ofrece_lo_ya_pedido_por_el_portal(self):
        a, b = self.articulo('A'), self.articulo('B')
        for articulo, estado in ((a, 'PENDIENTE'), (b, 'CANCELADO')):
            pedido = Pedido.objects.create(user=self.user, estado=estado, total=1)
            PedidoItem.objects.create(pedido=pedido, articulo=articulo, cantidad=1, precio_unitario=1)
        self.assertEqual(list(self.reponer(self.compras('A', 'B'))[0]), ['B'])

    def test_guarda_en_cache_pero_revisa_el_stock(self):
        articulo = self.articulo('A')
        self.reponer(self.compras('A'))
        articulo.stock = 0
        articulo.save()
        filas, leer = self.reponer([])
        leer.assert_not_called()
        self.assertEqual(filas, {})

    def test_si_fasa_falla_no_hay_sugerencias_ni_error(self):
        with mock.patch(LEER, side_effect=Exception('caída')), self.assertLogs('api.services.reposicion', 'ERROR'):
            respuesta = self.api.get('/api/sugerencias/reposicion/')
        self.assertEqual((respuesta.status_code, respuesta.data), (200, {'results': []}))

    def test_usuario_sin_cliente(self):
        self.api.force_authenticate(User.objects.create_user('suelto'))
        self.assertEqual(self.api.get('/api/sugerencias/reposicion/').data, {'results': []})

    def test_relacionados_en_orden_y_solo_los_que_se_pueden_pedir(self):
        for clave in ('A', 'B', 'D', 'E', 'F'):
            self.articulo(clave)
        self.articulo('C', stock=0)
        with mock.patch(RELACIONADOS, return_value=['A', 'E', 'C', 'B', 'D', 'F']):
            respuesta = self.api.get('/api/sugerencias/relacionados/?clave=A')
        self.assertEqual([f['articulo']['clave'] for f in respuesta.data['results']], ['E', 'B', 'D'])
        for mala in ('', 'X' * 13):
            self.assertEqual(self.api.get('/api/sugerencias/relacionados/', {'clave': mala}).status_code, 400)

    def test_los_precios_base_se_leen_una_vez_por_pedido(self):
        claves = ['A', 'B', 'C']
        for clave in claves:
            Favorito.objects.create(user=self.user, articulo=self.articulo(clave))
        with mock.patch('api.services.precios._precios_base_erp', return_value={}) as bases:
            lote = self.api.post('/api/consultar-precios-lote/', {'claves': claves}, format='json')
            self.assertEqual((sorted(lote.data['precios']), bases.call_count), (claves, 1))
            bases.reset_mock()
            filas, _ = self.reponer(self.compras(*claves))
            self.assertEqual(bases.call_count, 1)
        for clave in claves:
            self.assertEqual(filas[clave]['articulo']['precio_lista'], lote.data['precios'][clave])

    def agregar(self, **cambios):
        return self.api.post('/api/sugerencias/agregada/', {
            'clave': 'A', 'origen': 'comprar', 'cantidad': 10, **cambios}, format='json').status_code

    def test_registra_lo_agregado(self):
        self.articulo('A')
        self.assertEqual(self.agregar(), 204)
        fila = SugerenciaAgregada.objects.get()
        self.assertEqual((fila.usuario, fila.cliente, fila.articulo_id, fila.origen, fila.cantidad),
                         (self.user, self.cliente, 'A', 'comprar', 10))

    def test_rechaza_datos_invalidos_y_no_registra_staff(self):
        self.articulo('A')
        for malo in ({'origen': 'x'}, {'cantidad': 0}, {'cantidad': 'NaN'}, {'cantidad': None}, {'cantidad': 'Infinity'}):
            self.assertEqual(self.agregar(**malo), 400, malo)
        self.assertEqual(self.agregar(clave='NOESTA'), 404)
        self.user.is_staff = True
        self.assertEqual(self.agregar(), 204)
        self.assertFalse(SugerenciaAgregada.objects.exists())
