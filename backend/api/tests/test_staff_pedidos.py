"""Pedidos del staff: filtros, paginación y PATCH."""
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from api.models import Articulos, Cliente, FormaPago, Localidades, Pedido, PedidoItem

TZ_AR = ZoneInfo('America/Argentina/Buenos_Aires')


class StaffPedidosTests(TestCase):
    def setUp(self):
        self.localidad = Localidades.objects.create(codigo='0001', nombre='Posadas')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado')
        self.staff = User.objects.create_user(username='staff', is_staff=True)
        self.ana = User.objects.create_user(
            username='ana', email='ana@example.com', first_name='Ana', last_name='Perez')
        self.ana_cliente = Cliente.objects.create(
            user=self.ana, numero_cliente='00040', nombre='Ana Perez', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago,
            tipo_responsable_iva='C', direccion='Calle 1', whatsapp='3511234567')
        self.bruno = User.objects.create_user(
            username='bruno', email='bruno@example.com', first_name='Bruno', last_name='Diaz')
        self.bruno_cliente = Cliente.objects.create(
            user=self.bruno, numero_cliente='00041', nombre='Bruno Diaz', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago,
            tipo_responsable_iva='C')
        self.articulo = Articulos.objects.create(
            clave='0300106', nombre='Martillo', unidad='UN', peso=1,
            pblret1=Decimal('10'), pblrep1=Decimal('20'),
            pblret4=Decimal('10'), pblrep4=Decimal('20'),
            ultact=date.today(), visible='S', descripcion='Martillo de acero',
        )
        self.url = '/api/staff/pedidos/'
        self.api = APIClient()
        self.api.force_authenticate(self.staff)

    def _pedido(self, user, estado='PENDIENTE', fecha=None, items=1, total='100'):
        pedido = Pedido.objects.create(
            user=user, estado=estado, total=Decimal(total), condicion_pago=self.pago)
        if fecha is not None:
            Pedido.objects.filter(pk=pedido.pk).update(fecha_creacion=fecha)
        for _ in range(items):
            PedidoItem.objects.create(
                pedido=pedido, articulo=self.articulo, cantidad=Decimal('1'),
                precio_unitario=Decimal('10'))
        return pedido

    def test_anonimo_401_y_cliente_403(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        cliente_api = APIClient()
        cliente_api.force_authenticate(self.ana)
        self.assertEqual(cliente_api.get(self.url).status_code, 403)
        pedido = self._pedido(self.ana)
        self.assertEqual(
            cliente_api.patch(f'{self.url}{pedido.id}/', {'estado': 'CONFIRMADO'}, format='json').status_code,
            403)
        self.assertEqual(APIClient().patch(f'{self.url}{pedido.id}/', {}, format='json').status_code, 401)

    def test_estado_acepta_varios_separados_por_coma(self):
        pendiente = self._pedido(self.ana, 'PENDIENTE')
        confirmado = self._pedido(self.ana, 'CONFIRMADO')
        entregado = self._pedido(self.ana, 'ENTREGADO')

        ids = [p['id'] for p in self.api.get(self.url, {'estado': 'PENDIENTE,CONFIRMADO'}).data['results']]
        self.assertEqual(set(ids), {pendiente.id, confirmado.id})

        ids = [p['id'] for p in self.api.get(self.url, {'estado': 'ENTREGADO'}).data['results']]
        self.assertEqual(ids, [entregado.id])

    def test_buscar_por_pedido_nombre_numero_y_usuario(self):
        pedido = self._pedido(self.ana)
        self._pedido(self.bruno)

        def ids(buscar):
            return [p['id'] for p in self.api.get(self.url, {'buscar': buscar}).data['results']]

        self.assertEqual(ids(str(pedido.id)), [pedido.id])
        self.assertEqual(ids('Ana Perez'), [pedido.id])
        self.assertEqual(ids('00040'), [pedido.id])
        self.assertEqual(ids('ana'), [pedido.id])
        self.assertEqual(ids('Perez'), [pedido.id])

    def test_filtro_por_cliente(self):
        propio = self._pedido(self.ana)
        self._pedido(self.bruno)
        ids = [p['id'] for p in self.api.get(self.url, {'cliente': self.ana_cliente.id}).data['results']]
        self.assertEqual(ids, [propio.id])
        self.assertEqual(self.api.get(self.url, {'cliente': 'abc'}).status_code, 400)

    def test_filtros_de_fecha_y_fechas_invalidas(self):
        uno = self._pedido(self.ana, fecha=datetime(2026, 3, 10, 12, tzinfo=TZ_AR))
        dos = self._pedido(self.ana, fecha=datetime(2026, 3, 11, 12, tzinfo=TZ_AR))

        ids = [p['id'] for p in self.api.get(
            self.url, {'fecha_desde': '2026-03-11', 'fecha_hasta': '2026-03-11'}).data['results']]
        self.assertEqual(ids, [dos.id])
        ids = [p['id'] for p in self.api.get(
            self.url, {'fecha_desde': '2026-03-10', 'fecha_hasta': '2026-03-10'}).data['results']]
        self.assertEqual(ids, [uno.id])

        self.assertEqual(self.api.get(self.url, {'fecha_desde': '2026-13-01'}).status_code, 400)
        self.assertEqual(self.api.get(self.url, {'fecha_hasta': 'ayer'}).status_code, 400)

    def test_paginacion_invalida_400_y_tope_100(self):
        self._pedido(self.ana)
        for params in [
            {'page': 'abc'}, {'page': '0'}, {'page_size': 'abc'},
            {'page_size': '0'}, {'page_size': '-5'},
        ]:
            self.assertEqual(self.api.get(self.url, params).status_code, 400, params)

        data = self.api.get(self.url, {'page_size': 1000}).data
        self.assertEqual(data['pagination']['page_size'], 100)

    def test_parametros_actuales_siguen_funcionando(self):
        self._pedido(self.ana)
        self._pedido(self.bruno)
        data = self.api.get(self.url, {'usuario': 'ana', 'page_size': 5, 'page': 1}).data
        self.assertEqual(len(data['results']), 1)
        self.assertEqual(data['pagination']['current_page'], 1)
        self.assertEqual(data['pagination']['page_size'], 5)

    def test_consultas_constantes_con_mas_pedidos(self):
        self._pedido(self.ana)
        with CaptureQueriesContext(connection) as pocas:
            self.assertEqual(self.api.get(self.url, {'page_size': 5}).status_code, 200)

        for _ in range(12):
            self._pedido(self.bruno, items=3)
        with CaptureQueriesContext(connection) as muchas:
            self.assertEqual(self.api.get(self.url, {'page_size': 5}).status_code, 200)

        self.assertEqual(len(pocas), len(muchas))

    def test_pedido_de_60_articulos_se_serializa_completo(self):
        pedido = self._pedido(self.ana, items=60)
        data = self.api.get(self.url, {'buscar': str(pedido.id)}).data
        self.assertEqual(len(data['results'][0]['items']), 60)

    def test_pedido_de_usuario_sin_cliente(self):
        pedido = self._pedido(self.ana)
        self.ana_cliente.delete()
        response = self.api.get(self.url, {'buscar': str(pedido.id)})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data['results'][0]['cliente_id'])

    def test_patch_solo_estado(self):
        pedido = self._pedido(self.ana)
        response = self.api.patch(
            f'{self.url}{pedido.id}/', {'estado': 'CONFIRMADO'}, format='json')
        self.assertEqual(response.status_code, 200)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'CONFIRMADO')

        response = self.api.patch(
            f'{self.url}{pedido.id}/', {'estado': 'NO_EXISTE'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_patch_campos_inexistentes_con_datos_400(self):
        pedido = self._pedido(self.ana)
        for campo, valor in [
            ('notas', 'llamar antes'),
            ('email', 'otro@example.com'),
            ('telefono', '999'),
            ('direccion', 'Otra calle'),
        ]:
            response = self.api.patch(
                f'{self.url}{pedido.id}/', {campo: valor}, format='json')
            self.assertEqual(response.status_code, 400, campo)
            self.assertEqual(response.data['error'], f'No se puede modificar: {campo}')

    def test_patch_campos_inexistentes_vacios_o_iguales_se_ignoran(self):
        pedido = self._pedido(self.ana)
        response = self.api.patch(f'{self.url}{pedido.id}/', {
            'estado': 'CONFIRMADO',
            'email': self.ana.email,
            'telefono': self.ana_cliente.whatsapp,
            'direccion': self.ana_cliente.direccion,
            'notas': '',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'CONFIRMADO')
        self.assertFalse(hasattr(pedido, 'notas'))

    def test_patch_campo_del_modelo_no_permitido_400(self):
        pedido = self._pedido(self.ana)
        response = self.api.patch(f'{self.url}{pedido.id}/', {'total': '1'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['error'], 'No se puede modificar: total')

    def test_patch_404_y_payload_invalido(self):
        self.assertEqual(self.api.patch(f'{self.url}999999/', {'estado': 'CONFIRMADO'}, format='json').status_code, 404)
        pedido = self._pedido(self.ana)
        self.assertEqual(self.api.patch(f'{self.url}{pedido.id}/', [], format='json').status_code, 400)
