"""Filtros del catálogo: ?favoritos=1 y ?pedidos_antes=1."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from api.models import (
    ArticuloOculto, Articulos, Cliente, Favorito, FormaPago, Localidades,
    Pedido, PedidoItem,
)
from api.views import ArticuloViewSet


def _articulo(clave, visible='S', empresa_id=1, nombre=None):
    return Articulos.objects.create(
        clave=clave, unidad='UN', nombre=nombre or f'Art {clave}', peso=1,
        pblret1=Decimal('10'), pblrep1=Decimal('10'),
        pblret4=Decimal('10'), pblrep4=Decimal('10'),
        ultact=date.today(), visible=visible, descripcion='d',
        empresa_id=empresa_id,
    )


def _pedido(user, estado='PENDIENTE', fecha=None):
    pedido = Pedido.objects.create(user=user, estado=estado)
    if fecha is not None:
        Pedido.objects.filter(pk=pedido.pk).update(fecha_creacion=fecha)
        pedido.refresh_from_db()
    return pedido


def _item(pedido, articulo, cantidad='1'):
    return PedidoItem.objects.create(
        pedido=pedido, articulo=articulo,
        cantidad=Decimal(cantidad), precio_unitario=Decimal('10'),
        subtotal=Decimal('10'),
    )


class FiltrosCatalogoTests(TestCase):
    def setUp(self):
        self.localidad = Localidades.objects.create(codigo='8899', nombre='Localidad')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado', descuento=0, punitorio=0)
        self.user = User.objects.create_user(username='filtro-user')
        self.otro = User.objects.create_user(username='filtro-otro')
        self._cliente(self.user, '8899')
        self._cliente(self.otro, '8898')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def _cliente(self, user, numero):
        return Cliente.objects.create(
            user=user, numero_cliente=numero, nombre=f'Cliente {numero}',
            lista_precio='1', codigo_localidad=self.localidad,
            condicion_pago=self.pago, tipo_responsable_iva='C',
        )

    def _claves(self, **params):
        params.setdefault('page_size', 100)
        response = self.api.get('/api/articulos/', params)
        self.assertEqual(response.status_code, 200)
        return [r['clave'] for r in response.data['results']]

    # --- favoritos ---

    def test_favoritos_solo_del_usuario(self):
        _articulo('FAV-A')
        _articulo('FAV-B')
        Favorito.objects.create(user=self.user, articulo_id='FAV-A')
        Favorito.objects.create(user=self.otro, articulo_id='FAV-B')

        self.assertEqual(self._claves(favoritos=1), ['FAV-A'])

    def test_favoritos_acepta_1_true_y_s(self):
        _articulo('FAV-A')
        Favorito.objects.create(user=self.user, articulo_id='FAV-A')

        for valor in ('1', 'true', 's', 'S'):
            self.assertEqual(self._claves(favoritos=valor), ['FAV-A'], valor)

    def test_favorito_de_articulo_no_visible_no_aparece(self):
        _articulo('FAV-VISIBLE')
        _articulo('FAV-OCULTO', visible='N')
        Favorito.objects.create(user=self.user, articulo_id='FAV-VISIBLE')
        Favorito.objects.create(user=self.user, articulo_id='FAV-OCULTO')

        self.assertEqual(self._claves(favoritos=1), ['FAV-VISIBLE'])

    # --- pedidos antes ---

    def test_pedidos_antes_solo_del_usuario(self):
        articulo_a = _articulo('PED-A')
        articulo_b = _articulo('PED-B')
        _item(_pedido(self.user), articulo_a)
        _item(_pedido(self.otro), articulo_b)

        self.assertEqual(self._claves(pedidos_antes=1), ['PED-A'])

    def test_pedidos_antes_acepta_1_true_y_s(self):
        articulo = _articulo('PED-A')
        _item(_pedido(self.user), articulo)

        for valor in ('1', 'true', 's', 'S'):
            self.assertEqual(self._claves(pedidos_antes=valor), ['PED-A'], valor)

    def test_pedido_cancelado_no_muestra_sus_articulos(self):
        articulo = _articulo('PED-CANCEL')
        _item(_pedido(self.user, estado='CANCELADO'), articulo)

        self.assertEqual(self._claves(pedidos_antes=1), [])

    def test_articulo_en_pedido_cancelado_y_vigente_si_aparece(self):
        articulo = _articulo('PED-MIX')
        _item(_pedido(self.user, estado='CANCELADO'), articulo)
        _item(_pedido(self.user, estado='CONFIRMADO'), articulo)

        self.assertEqual(self._claves(pedidos_antes=1), ['PED-MIX'])

    def test_sin_duplicados_con_el_mismo_articulo_varias_veces(self):
        articulo = _articulo('PED-REPE')
        pedido = _pedido(self.user)
        _item(pedido, articulo, cantidad='2')
        _item(pedido, articulo, cantidad='3')
        _item(_pedido(self.user), articulo)

        self.assertEqual(self._claves(pedidos_antes=1), ['PED-REPE'])

    def test_orden_por_ultimo_pedido_y_clave(self):
        articulo_a = _articulo('ORD-A')
        articulo_b = _articulo('ORD-B')
        articulo_c = _articulo('ORD-C')
        ahora = timezone.now()
        _item(_pedido(self.user, fecha=ahora - timedelta(days=2)), articulo_a)
        _item(_pedido(self.user, fecha=ahora - timedelta(days=1)), articulo_c)
        _item(_pedido(self.user, fecha=ahora - timedelta(days=1)), articulo_b)

        # B y C comparten la última fecha: desempata la clave.
        self.assertEqual(self._claves(pedidos_antes=1), ['ORD-B', 'ORD-C', 'ORD-A'])

    def test_usa_el_pedido_mas_reciente_de_cada_articulo(self):
        articulo_a = _articulo('ORD-VIEJO')
        articulo_b = _articulo('ORD-NUEVO')
        ahora = timezone.now()
        _item(_pedido(self.user, fecha=ahora - timedelta(days=3)), articulo_a)
        _item(_pedido(self.user, fecha=ahora - timedelta(days=2)), articulo_b)
        _item(_pedido(self.user, fecha=ahora - timedelta(days=1)), articulo_a)

        self.assertEqual(self._claves(pedidos_antes=1), ['ORD-VIEJO', 'ORD-NUEVO'])

    def test_ocultos_y_no_visibles_excluidos(self):
        visible = _articulo('FIL-VISIBLE')
        _articulo('FIL-OCULTO-REGLA')
        _articulo('FIL-NO-VISIBLE', visible='N')
        ArticuloOculto.objects.create(tipo=ArticuloOculto.TIPO_EXACTA, patron='FIL-OCULTO-REGLA')
        pedido = _pedido(self.user)
        for articulo in Articulos.objects.all():
            _item(pedido, articulo)

        self.assertEqual(self._claves(pedidos_antes=1), ['FIL-VISIBLE'])
        self.assertEqual(self._claves(favoritos=1, pedidos_antes=1), [])

    def test_combina_con_search(self):
        martillo = _articulo('BUS-MART', nombre='MARTILLO')
        _articulo('BUS-CLAVO', nombre='CLAVO')
        pedido = _pedido(self.user)
        _item(pedido, martillo)
        _item(pedido, Articulos.objects.get(clave='BUS-CLAVO'))

        self.assertEqual(self._claves(pedidos_antes=1, search='MARTILLO'), ['BUS-MART'])

    def test_combina_favoritos_con_oferta(self):
        ambos = _articulo('COM-AMBOS')
        ambos.oferta = 'S'
        ambos.stock = Decimal('5')
        ambos.save()
        _articulo('COM-SOLOFAV')
        Favorito.objects.create(user=self.user, articulo_id='COM-AMBOS')
        Favorito.objects.create(user=self.user, articulo_id='COM-SOLOFAV')

        self.assertEqual(self._claves(favoritos=1, oferta=1), ['COM-AMBOS'])

    def test_paginacion(self):
        for numero in range(1, 6):
            clave = f'PAG-{numero:02d}'
            _articulo(clave)
            Favorito.objects.create(user=self.user, articulo_id=clave)

        primera = self.api.get('/api/articulos/', {'favoritos': 1, 'page_size': 2})
        self.assertEqual(primera.status_code, 200)
        self.assertEqual(primera.data['count'], 5)
        self.assertEqual(primera.data['total_pages'], 3)
        self.assertEqual([r['clave'] for r in primera.data['results']], ['PAG-01', 'PAG-02'])

        segunda = self.api.get('/api/articulos/', {'favoritos': 1, 'page_size': 2, 'page': 2})
        self.assertEqual(segunda.data['current_page'], 2)
        self.assertEqual([r['clave'] for r in segunda.data['results']], ['PAG-03', 'PAG-04'])

    def test_anonimo_no_recibe_el_catalogo_completo_con_los_filtros(self):
        _articulo('ANON-A')
        _articulo('ANON-B')
        anonimo = APIClient()

        # El endpoint ya exige sesión: 401 para anónimos, con o sin filtros.
        for params in ({}, {'favoritos': 1}, {'pedidos_antes': 1}, {'favoritos': 'true'}, {'pedidos_antes': 's'}):
            response = anonimo.get('/api/articulos/', {'page_size': 100, **params})
            self.assertEqual(response.status_code, 401, params)

    def test_otra_empresa_no_aparece(self):
        _articulo('EMP-PROPIA')
        _articulo('EMP-AJENA', empresa_id=2)
        Favorito.objects.create(user=self.user, articulo_id='EMP-PROPIA')
        Favorito.objects.create(user=self.user, articulo_id='EMP-AJENA')

        self.assertEqual(self._claves(favoritos=1), ['EMP-PROPIA'])

    def test_staff_sin_cliente_puede_filtrar(self):
        staff = User.objects.create_user(username='filtro-staff', is_staff=True)
        articulo = _articulo('STAFF-A')
        Favorito.objects.create(user=staff, articulo=articulo)
        self.api.force_authenticate(staff)

        self.assertEqual(self._claves(favoritos=1), ['STAFF-A'])

    def test_cantidad_de_consultas_constante(self):
        def crear(desde, hasta, con_filtros):
            for numero in range(desde, hasta):
                clave = f'SQL-{numero:03d}'
                _articulo(clave)
                if con_filtros:
                    Favorito.objects.create(user=self.user, articulo_id=clave)
                    _item(_pedido(self.user), Articulos.objects.get(clave=clave))

        def medir():
            factory = APIRequestFactory()
            request = factory.get('/api/articulos/', {'favoritos': 1, 'pedidos_antes': 1})
            force_authenticate(request, user=self.user)
            view = ArticuloViewSet()
            view.request = Request(request)
            view.format_kwarg = None
            with CaptureQueriesContext(connection) as consultas:
                resultado = list(view.get_queryset())
            return len(consultas), len(resultado)

        crear(0, 5, True)
        crear(100, 103, False)
        cinco = medir()

        crear(5, 50, True)
        crear(103, 108, False)
        cincuenta = medir()

        self.assertEqual(cinco[1], 5)
        self.assertEqual(cincuenta[1], 50)
        self.assertEqual(cinco[0], cincuenta[0])
