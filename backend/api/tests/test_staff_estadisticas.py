"""Estadísticas del staff y correcciones del panel anterior."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    Articulos,
    Busqueda,
    Cliente,
    ConsultaPrecio,
    ExportEvent,
    Favorito,
    FormaPago,
    Localidades,
    Pedido,
    ProductoAbierto,
    RegistroSesion,
)
from api.services.estadisticas_staff import calcular_estadisticas

TZ_AR = ZoneInfo('America/Argentina/Buenos_Aires')

HOY = date(2026, 3, 10)


def _ar(anio, mes, dia, hora, minuto=0):
    return datetime(anio, mes, dia, hora, minuto, tzinfo=TZ_AR)


class EstadisticasStaffTests(TestCase):
    def setUp(self):
        self.localidad = Localidades.objects.create(codigo='0001', nombre='Posadas')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado')
        self.staff = User.objects.create_user(username='staff', is_staff=True)
        self.ana = User.objects.create_user(username='ana', email='ana@example.com')
        self.cliente = Cliente.objects.create(
            user=self.ana, numero_cliente='00040', nombre='Ana Perez', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago,
            tipo_responsable_iva='C')
        self.otro = User.objects.create_user(username='bruno')
        self.otro_cliente = Cliente.objects.create(
            user=self.otro, numero_cliente='00041', nombre='Bruno Diaz', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago,
            tipo_responsable_iva='C')
        self.articulo = self._articulo('0300106', 'Martillo', empresa=1)
        self.articulo2 = self._articulo('0300107', 'Clavo', empresa=2)
        self.api = APIClient()
        self.api.force_authenticate(self.staff)
        self.url = '/api/staff/estadisticas/'

    def _articulo(self, clave, nombre, empresa=1):
        return Articulos.objects.create(
            clave=clave, nombre=nombre, unidad='UN', peso=1,
            pblret1=Decimal('10'), pblrep1=Decimal('20'),
            pblret4=Decimal('10'), pblrep4=Decimal('20'),
            ultact=date.today(), visible='S', descripcion=nombre,
            empresa_id=empresa)

    def _pedido(self, cuando, total='100', estado='PENDIENTE', user=None):
        pedido = Pedido.objects.create(
            user=user or self.ana, estado=estado, total=Decimal(total),
            condicion_pago=self.pago)
        Pedido.objects.filter(pk=pedido.pk).update(fecha_creacion=cuando)
        return pedido

    def _sesion(self, cuando, user=None, ua='Mozilla/5.0 (Windows NT 10.0)'):
        return RegistroSesion.objects.create(
            usuario=user or self.ana, inicio_sesion=cuando, user_agent=ua)

    def _producto(self, articulo, cuando, veces=1, user=None):
        return ProductoAbierto.objects.create(
            usuario=user or self.ana, cliente=self.cliente, articulo=articulo,
            tipo='detalle', fecha=cuando.date(), veces=veces,
            primera_vez=cuando, ultima_vez=cuando)

    def _favorito(self, articulo, cuando, user=None):
        fila = Favorito.objects.create(user=user or self.ana, articulo=articulo)
        Favorito.objects.filter(pk=fila.pk).update(fecha_creacion=cuando)
        return fila

    def _consulta(self, articulo, cuando, user=None):
        fila = ConsultaPrecio.objects.create(usuario=user or self.ana, articulo=articulo)
        ConsultaPrecio.objects.filter(pk=fila.pk).update(fecha_hora=cuando)
        return fila

    def _busqueda(self, texto, cuando, user=None):
        fila = Busqueda.objects.create(user=user or self.ana, query=texto)
        Busqueda.objects.filter(pk=fila.pk).update(timestamp=cuando)
        return fila

    def test_permisos_y_dias_validos(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        cliente_api = APIClient()
        cliente_api.force_authenticate(self.ana)
        self.assertEqual(cliente_api.get(self.url).status_code, 403)
        for dias in (7, 30, 90, 365):
            self.assertEqual(self.api.get(self.url, {'dias': dias}).status_code, 200, dias)
        self.assertEqual(self.api.get(self.url).status_code, 200)
        for dias in (15, 0, -7, 'abc'):
            self.assertEqual(self.api.get(self.url, {'dias': dias}).status_code, 400, dias)

    def test_ventas_por_dia_dia_argentina_sin_cancelados_y_dias_vacios(self):
        self._pedido(_ar(2026, 3, 10, 20, 59), '10')
        self._pedido(_ar(2026, 3, 10, 21, 30), '20')
        self._pedido(_ar(2026, 3, 10, 23, 59), '30')
        self._pedido(_ar(2026, 3, 10, 12, 0), '999', estado='CANCELADO')
        self._pedido(_ar(2026, 3, 9, 23, 59), '5')
        self._pedido(_ar(2026, 3, 3, 12, 0), '7')  # período anterior

        data = calcular_estadisticas(7, hoy=HOY)
        por_dia = {fila['dia']: fila for fila in data['ventas_por_dia']}
        self.assertEqual(len(data['ventas_por_dia']), 7)
        self.assertEqual(data['ventas_por_dia'][0]['dia'], '2026-03-04')
        self.assertEqual(por_dia['2026-03-10']['ventas'], 60)
        self.assertEqual(por_dia['2026-03-10']['pedidos'], 3)
        self.assertEqual(por_dia['2026-03-09']['ventas'], 5)
        self.assertEqual(por_dia['2026-03-08'], {'dia': '2026-03-08', 'ventas': 0, 'pedidos': 0})
        self.assertEqual(data['totales']['ventas'], 65)
        self.assertEqual(data['totales']['pedidos'], 4)
        self.assertEqual(data['totales']['anterior_ventas'], 7)
        self.assertEqual(data['totales']['anterior_pedidos'], 1)

    def test_clientes_activos_por_hora_y_dispositivo_sin_staff(self):
        self._sesion(_ar(2026, 3, 10, 10, 0), ua='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)')
        self._sesion(_ar(2026, 3, 10, 10, 30), ua='Mozilla/5.0 (Windows NT 10.0)')
        self._sesion(_ar(2026, 3, 10, 11, 0), user=self.otro, ua='curl/8')
        self._sesion(_ar(2026, 3, 10, 12, 0), user=self.staff, ua='Mozilla/5.0 (Windows NT 10.0)')
        self._sesion(_ar(2026, 3, 2, 12, 0))  # fuera del período

        data = calcular_estadisticas(7, hoy=HOY)
        self.assertEqual(data['clientes_activos'], 2)
        self.assertEqual(
            data['ingresos_por_dispositivo'], {'celular': 1, 'escritorio': 1, 'otro': 1})
        self.assertEqual(data['ingresos_por_hora'][10]['promedio'], round(2 / 7, 2))
        self.assertEqual(data['ingresos_por_hora'][11]['promedio'], round(1 / 7, 2))
        self.assertEqual(data['ingresos_por_hora'][12]['promedio'], 0)

    def test_rankings_respetan_empresa_y_normalizan_busquedas(self):
        self._producto(self.articulo, _ar(2026, 3, 10, 10), veces=3)
        self._producto(self.articulo2, _ar(2026, 3, 10, 10), veces=8)
        self._favorito(self.articulo, _ar(2026, 3, 10, 10))
        self._favorito(self.articulo2, _ar(2026, 3, 10, 10))
        self._consulta(self.articulo, _ar(2026, 3, 10, 10))
        self._consulta(self.articulo2, _ar(2026, 3, 10, 10))
        self._busqueda(' Martillo ', _ar(2026, 3, 10, 10))
        self._busqueda('martillo', _ar(2026, 3, 10, 11))
        self._busqueda('CLAVO', _ar(2026, 3, 10, 12))
        self._busqueda('martillo', _ar(2026, 3, 10, 12), user=self.staff)  # staff no cuenta

        data = calcular_estadisticas(7, hoy=HOY)
        self.assertEqual([p['clave'] for p in data['productos_abiertos']], ['0300106'])
        self.assertEqual(data['productos_abiertos'][0]['total'], 3)
        self.assertEqual([p['clave'] for p in data['productos_favoritos']], ['0300106'])
        self.assertEqual([p['clave'] for p in data['productos_consultados']], ['0300106'])
        self.assertEqual(
            data['palabras_buscadas'],
            [{'texto': 'martillo', 'total': 2}, {'texto': 'clavo', 'total': 1}])

    def test_consultas_constantes(self):
        self._pedido(_ar(2026, 3, 10, 10))
        self._sesion(_ar(2026, 3, 10, 10))
        self._producto(self.articulo, _ar(2026, 3, 10, 10))
        with CaptureQueriesContext(connection) as pocas:
            calcular_estadisticas(30, hoy=HOY)

        for indice in range(15):
            nuevo = self._articulo(f'0400{indice:03d}', f'Producto {indice}')
            self._pedido(_ar(2026, 3, 10, 10), str(indice + 1))
            self._sesion(_ar(2026, 3, 10, 10))
            self._producto(nuevo, _ar(2026, 3, 10, 10))
            self._favorito(nuevo, _ar(2026, 3, 10, 10))
            self._consulta(self.articulo, _ar(2026, 3, 10, 10))
            self._busqueda(f'tema {indice}', _ar(2026, 3, 10, 10))
        with CaptureQueriesContext(connection) as muchas:
            calcular_estadisticas(30, hoy=HOY)

        self.assertEqual(len(pocas), len(muchas))


class CorreccionesPanelAnteriorTests(TestCase):
    def setUp(self):
        self.pago = FormaPago.objects.create(id='00', nombre='Contado')
        self.staff = User.objects.create_user(username='staff', is_staff=True)
        self.ana = User.objects.create_user(username='ana')
        self.api = APIClient()
        self.api.force_authenticate(self.staff)

    def _pedido(self, cuando, total='100', estado='PENDIENTE'):
        pedido = Pedido.objects.create(
            user=self.ana, estado=estado, total=Decimal(total), condicion_pago=self.pago)
        Pedido.objects.filter(pk=pedido.pk).update(fecha_creacion=cuando)
        return pedido

    def test_session_metrics_cuenta_desde_medianoche_argentina(self):
        ahora = _ar(2026, 3, 10, 12, 0)
        # 22:30 del 09/03 en Argentina: con la medianoche UTC (21:00 AR) vieja
        # se contaba como "hoy"; con la medianoche argentina no.
        RegistroSesion.objects.create(usuario=self.ana, inicio_sesion=_ar(2026, 3, 9, 22, 30))
        RegistroSesion.objects.create(usuario=self.ana, inicio_sesion=_ar(2026, 3, 10, 0, 30))

        with mock.patch(
            'api.staff_views.timezone.now',
            return_value=ahora.astimezone(ZoneInfo('UTC')),
        ):
            data = self.api.get('/api/staff/session-metrics/').data
        self.assertEqual(data['sessionsToday'], 1)

    def test_daily_sales_agrupa_por_dia_argentina(self):
        # Ayer: todas las horas ya pasaron y siguen dentro de los 30 días.
        ayer = timezone.localtime(timezone.now(), TZ_AR).date() - timedelta(days=1)
        base = datetime.combine(ayer, datetime.min.time(), tzinfo=TZ_AR)
        self._pedido(base + timedelta(hours=20, minutes=59), '10')
        self._pedido(base + timedelta(hours=21, minutes=30), '20')
        self._pedido(base + timedelta(hours=23, minutes=59), '30')
        self._pedido(base + timedelta(hours=12), '999', estado='CANCELADO')

        data = self.api.get('/api/staff/daily-sales/').data
        dia = ayer.isoformat()
        self.assertEqual(data['dates'], [dia])
        self.assertEqual(data['sales'], [60.0])

    def test_sales_summary_no_suma_cancelados(self):
        self._pedido(timezone.now(), '100')
        self._pedido(timezone.now(), '50', estado='CANCELADO')
        data = self.api.get('/api/staff/sales-summary/').data
        self.assertEqual(data['total_orders'], 1)
        self.assertEqual(data['total_sales'], Decimal('100'))
        self.assertEqual(data['sales_last_30_days'], Decimal('100'))
