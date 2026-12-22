"""Registro de productos abiertos (detalle / foto) por cliente y día."""
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib import admin
from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from django.db.models import QuerySet
from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.admin import ProductoAbiertoAdmin
from api.models import Articulos, Cliente, FormaPago, Localidades, ProductoAbierto

TZ_AR = ZoneInfo('America/Argentina/Buenos_Aires')


def _momento(anio, mes, dia, hora, minuto):
    return datetime(anio, mes, dia, hora, minuto, tzinfo=TZ_AR)


@contextmanager
def _reloj(cuando):
    """Congela django.utils.timezone.now (y por lo tanto localdate)."""
    with mock.patch('django.utils.timezone.now', return_value=cuando):
        yield


def _articulo(clave, visible='S', empresa_id=None, nombre='Producto'):
    return Articulos.objects.create(
        clave=clave, nombre=nombre, unidad='UN', peso=1,
        pblret1=Decimal('10'), pblrep1=Decimal('20'),
        pblret4=Decimal('10'), pblrep4=Decimal('20'),
        ultact=date.today(), visible=visible, descripcion=nombre,
        empresa_id=empresa_id if empresa_id is not None else settings.EMPRESA_ID,
    )


class ProductoAbiertoTests(TestCase):
    def setUp(self):
        self.localidad = Localidades.objects.create(codigo='8899', nombre='Localidad')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado', descuento=0, punitorio=0)
        self.user = User.objects.create_user(username='cliente')
        self.cliente = self._cliente(self.user, '10001')
        self.articulo = _articulo('0300106')
        self.url = '/api/productos-abiertos/'
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def _cliente(self, user, numero):
        return Cliente.objects.create(
            user=user, numero_cliente=numero, nombre=f'Cliente {numero}',
            lista_precio='1', codigo_localidad=self.localidad,
            condicion_pago=self.pago, tipo_responsable_iva='C',
        )

    def _post(self, clave='0300106', tipo='detalle'):
        return self.api.post(self.url, {'clave': clave, 'tipo': tipo}, format='json')

    def test_primera_apertura(self):
        response = self._post()

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b'')
        fila = ProductoAbierto.objects.get()
        self.assertEqual(fila.usuario, self.user)
        self.assertEqual(fila.cliente, self.cliente)
        self.assertEqual(fila.articulo, self.articulo)
        self.assertEqual(fila.tipo, 'detalle')
        self.assertEqual(fila.fecha, timezone.localdate())
        self.assertEqual(fila.veces, 1)
        self.assertEqual(fila.primera_vez, fila.ultima_vez)

    def test_repetida_el_mismo_dia_suma_veces_y_actualiza_ultima_vez(self):
        primera = _momento(2026, 3, 10, 10, 0)
        segunda = _momento(2026, 3, 10, 18, 30)
        with _reloj(primera):
            self.assertEqual(self._post().status_code, 204)
        with _reloj(segunda):
            self.assertEqual(self._post().status_code, 204)

        self.assertEqual(ProductoAbierto.objects.count(), 1)
        fila = ProductoAbierto.objects.get()
        self.assertEqual(fila.veces, 2)
        self.assertEqual(fila.primera_vez, primera)
        self.assertEqual(fila.ultima_vez, segunda)

    def test_detalle_y_foto_son_filas_separadas(self):
        self._post(tipo='detalle')
        self._post(tipo='foto')

        self.assertEqual(ProductoAbierto.objects.count(), 2)
        self.assertEqual(
            set(ProductoAbierto.objects.values_list('tipo', flat=True)),
            {'detalle', 'foto'},
        )

    def test_otro_dia_crea_otra_fila(self):
        with _reloj(_momento(2026, 3, 10, 23, 30)):
            self._post()
        with _reloj(_momento(2026, 3, 11, 10, 0)):
            self._post()

        self.assertEqual(ProductoAbierto.objects.count(), 2)
        self.assertEqual(
            list(ProductoAbierto.objects.order_by('fecha').values_list('fecha', flat=True)),
            [date(2026, 3, 10), date(2026, 3, 11)],
        )

    def test_cambio_de_dia_a_las_23_30_y_00_30_de_argentina(self):
        with _reloj(_momento(2026, 3, 10, 23, 30)):
            self._post()
        with _reloj(_momento(2026, 3, 11, 0, 30)):
            self._post()

        self.assertEqual(ProductoAbierto.objects.count(), 2)
        self.assertEqual(
            list(ProductoAbierto.objects.order_by('fecha').values_list('fecha', flat=True)),
            [date(2026, 3, 10), date(2026, 3, 11)],
        )

    def test_dos_usuarios_tienen_filas_separadas(self):
        otro = User.objects.create_user(username='otro')
        self._cliente(otro, '10002')
        self._post()
        self.api.force_authenticate(otro)
        self._post()

        self.assertEqual(ProductoAbierto.objects.count(), 2)
        self.assertEqual(
            set(ProductoAbierto.objects.values_list('usuario__username', flat=True)),
            {'cliente', 'otro'},
        )

    def test_staff_no_guarda_nada(self):
        staff = User.objects.create_user(username='staff', is_staff=True)
        self.api.force_authenticate(staff)

        response = self._post()

        self.assertEqual(response.status_code, 204)
        self.assertEqual(ProductoAbierto.objects.count(), 0)

    def test_anonimo_401(self):
        anonimo = APIClient()
        response = anonimo.post(self.url, {'clave': '0300106', 'tipo': 'detalle'}, format='json')

        self.assertEqual(response.status_code, 401)
        self.assertEqual(ProductoAbierto.objects.count(), 0)

    def test_entradas_invalidas_400(self):
        casos = [
            {},
            {'tipo': 'detalle'},
            {'clave': '', 'tipo': 'detalle'},
            {'clave': '   ', 'tipo': 'detalle'},
            {'clave': None, 'tipo': 'detalle'},
            {'clave': 123, 'tipo': 'detalle'},
            {'clave': ['0300106'], 'tipo': 'detalle'},
            {'clave': 'A' * 13, 'tipo': 'detalle'},
            {'clave': '0300106'},
            {'clave': '0300106', 'tipo': 'otro'},
            {'clave': '0300106', 'tipo': 123},
        ]
        for datos in casos:
            response = self.api.post(self.url, datos, format='json')
            self.assertEqual(response.status_code, 400, datos)

        response = self.api.post(self.url, [], format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(ProductoAbierto.objects.count(), 0)

    def test_articulo_inexistente_404(self):
        self.assertEqual(self._post(clave='NOEXISTE').status_code, 404)
        self.assertEqual(ProductoAbierto.objects.count(), 0)

    def test_articulo_de_otra_empresa_404(self):
        _articulo('OTRA001', empresa_id=settings.EMPRESA_ID + 1)

        self.assertEqual(self._post(clave='OTRA001').status_code, 404)
        self.assertEqual(ProductoAbierto.objects.count(), 0)

    def test_articulo_no_visible_404(self):
        _articulo('OCULTO1', visible='N')

        self.assertEqual(self._post(clave='OCULTO1').status_code, 404)
        self.assertEqual(ProductoAbierto.objects.count(), 0)

    def test_usuario_sin_cliente_guarda_con_cliente_nulo(self):
        sin_cliente = User.objects.create_user(username='sin-cliente')
        self.api.force_authenticate(sin_cliente)

        response = self._post()

        self.assertEqual(response.status_code, 204)
        fila = ProductoAbierto.objects.get()
        self.assertIsNone(fila.cliente)
        self.assertEqual(fila.usuario, sin_cliente)

    def test_choque_simultaneo_termina_en_una_fila_con_veces_correcto(self):
        primera = _momento(2026, 3, 10, 10, 0)
        segunda = _momento(2026, 3, 10, 11, 0)
        ProductoAbierto.objects.create(
            usuario=self.user, cliente=self.cliente, articulo=self.articulo,
            tipo='detalle', fecha=primera.date(), veces=1,
            primera_vez=primera, ultima_vez=primera,
        )

        # Simula la carrera: la comprobación previa no ve la fila que la otra
        # solicitud acaba de crear, así que create choca con el UNIQUE.
        original_first = QuerySet.first
        ya_choco = {'valor': False}

        def first_que_choca(queryset):
            if queryset.model is ProductoAbierto and not ya_choco['valor']:
                ya_choco['valor'] = True
                return None
            return original_first(queryset)

        with _reloj(segunda), mock.patch.object(QuerySet, 'first', first_que_choca):
            response = self._post()

        self.assertEqual(response.status_code, 204)
        self.assertEqual(ProductoAbierto.objects.count(), 1)
        fila = ProductoAbierto.objects.get()
        self.assertEqual(fila.veces, 2)
        self.assertEqual(fila.primera_vez, primera)
        self.assertEqual(fila.ultima_vez, segunda)

    def test_admin_solo_lectura(self):
        superuser = User.objects.create_superuser(username='admin', password='x')
        request = RequestFactory().get('/admin/')
        request.user = superuser
        admin_producto = ProductoAbiertoAdmin(ProductoAbierto, AdminSite())

        self.assertIsInstance(admin.site._registry.get(ProductoAbierto), ProductoAbiertoAdmin)
        self.assertFalse(admin_producto.has_add_permission(request))
        self.assertFalse(admin_producto.has_change_permission(request))
        self.assertFalse(admin_producto.has_delete_permission(request))
        self.assertEqual(
            list(admin_producto.list_display),
            ['fecha', 'cliente', 'usuario', 'articulo', 'tipo', 'veces', 'ultima_vez'],
        )
        self.assertEqual(admin_producto.list_filter, ('tipo', 'fecha'))
        self.assertEqual(
            admin_producto.search_fields,
            ('cliente__nombre', 'cliente__numero_cliente', 'articulo__clave', 'articulo__nombre'),
        )
        self.assertEqual(
            admin_producto.list_select_related, ('cliente', 'usuario', 'articulo'),
        )
