"""Notas internas de los pedidos en el panel de staff."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from api.models import Articulos, Cliente, FormaPago, Localidades, Pedido, PedidoItem, PedidoNota


class StaffNotasTests(TestCase):
    def setUp(self):
        self.localidad = Localidades.objects.create(codigo='0001', nombre='Posadas')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado')
        self.staff = User.objects.create_user(
            username='staff', password='x', is_staff=True, first_name='Sofía', last_name='Staff')
        self.ana = User.objects.create_user(username='ana', email='ana@example.com')
        self.ana_cliente = Cliente.objects.create(
            user=self.ana, numero_cliente='00040', nombre='Ana Perez', lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago,
            tipo_responsable_iva='C')
        self.articulo = Articulos.objects.create(
            clave='0300106', nombre='Martillo', unidad='UN', peso=1,
            pblret1=Decimal('10'), pblrep1=Decimal('20'),
            pblret4=Decimal('10'), pblrep4=Decimal('20'),
            ultact=date.today(), visible='S', descripcion='Martillo de acero')
        self.pedido = Pedido.objects.create(
            user=self.ana, estado='PENDIENTE', total=Decimal('100'),
            condicion_pago=self.pago)
        PedidoItem.objects.create(
            pedido=self.pedido, articulo=self.articulo, cantidad=Decimal('1'),
            precio_unitario=Decimal('10'))
        self.url = f'/api/staff/pedidos/{self.pedido.id}/notas/'
        self.api = APIClient()
        self.api.force_authenticate(self.staff)

    def _nota(self, texto='Nota', autor=None):
        return PedidoNota.objects.create(
            pedido=self.pedido, autor=autor or self.staff,
            autor_nombre=(autor or self.staff).username, texto=texto)

    def test_permisos_401_y_403(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        self.assertEqual(APIClient().post(self.url, {'texto': 'x'}, format='json').status_code, 401)

        cliente_api = APIClient()
        cliente_api.force_authenticate(self.ana)
        self.assertEqual(cliente_api.get(self.url).status_code, 403)
        self.assertEqual(cliente_api.post(self.url, {'texto': 'x'}, format='json').status_code, 403)

    def test_alta_recorta_y_responde_201(self):
        response = self.api.post(self.url, {'texto': '  Llamar antes de enviar  '}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['texto'], 'Llamar antes de enviar')
        self.assertEqual(response.data['autor'], self.staff.id)
        self.assertEqual(response.data['autor_nombre'], 'Sofía Staff')
        nota = PedidoNota.objects.get()
        self.assertEqual(nota.pedido_id, self.pedido.id)
        self.assertEqual(nota.autor_id, self.staff.id)

    def test_autor_sale_de_la_sesion_y_no_del_cuerpo(self):
        response = self.api.post(
            self.url, {'texto': 'Hola', 'autor': self.ana.id, 'autor_nombre': 'Ana'},
            format='json')
        self.assertEqual(response.status_code, 201)
        nota = PedidoNota.objects.get()
        self.assertEqual(nota.autor_id, self.staff.id)
        self.assertEqual(nota.autor_nombre, 'Sofía Staff')

    def test_limites_del_texto(self):
        self.assertEqual(self.api.post(self.url, {}, format='json').status_code, 400)
        self.assertEqual(self.api.post(self.url, {'texto': '   '}, format='json').status_code, 400)
        self.assertEqual(self.api.post(self.url, {'texto': 123}, format='json').status_code, 400)
        self.assertEqual(
            self.api.post(self.url, {'texto': 'a' * 1001}, format='json').status_code, 400)
        self.assertEqual(
            self.api.post(self.url, {'texto': 'a' * 1000}, format='json').status_code, 201)
        self.assertEqual(PedidoNota.objects.count(), 1)

    def test_pedido_inexistente_404(self):
        url = '/api/staff/pedidos/999999/notas/'
        self.assertEqual(self.api.get(url).status_code, 404)
        self.assertEqual(self.api.post(url, {'texto': 'x'}, format='json').status_code, 404)

    def test_no_se_edita_ni_se_borra_405(self):
        nota = self._nota()
        for metodo in ('put', 'patch', 'delete'):
            response = getattr(self.api, metodo)(f'{self.url}', {'texto': 'otro'}, format='json')
            self.assertEqual(response.status_code, 405, metodo)
        self.assertEqual(PedidoNota.objects.get(pk=nota.pk).texto, 'Nota')

    def test_listado_ordenado(self):
        primera = self._nota('Primera')
        segunda = self._nota('Segunda')
        response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([n['id'] for n in response.data['results']], [primera.id, segunda.id])

    def test_html_se_guarda_tal_cual_y_se_escapa_en_la_respuesta(self):
        texto = '<b>Ojo</b> con el 🚚\nsalto de línea'
        response = self.api.post(self.url, {'texto': texto}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(PedidoNota.objects.get().texto, texto)

    def test_autor_eliminado_queda_en_null(self):
        nota = self._nota()
        self.staff.delete()
        nota.refresh_from_db()
        self.assertIsNone(nota.autor)
        otro_staff = User.objects.create_user(username='staff2', is_staff=True)
        self.api.force_authenticate(otro_staff)
        response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'][0]['autor_nombre'], 'staff')

    def test_cantidad_en_la_lista_y_consultas_constantes(self):
        self._nota('Una')
        self._nota('Dos')
        fila = next(
            p for p in self.api.get('/api/staff/pedidos/').data['results']
            if p['id'] == self.pedido.id)
        self.assertEqual(fila['notas_cantidad'], 2)

        with CaptureQueriesContext(connection) as pocas:
            self.assertEqual(self.api.get('/api/staff/pedidos/', {'page_size': 5}).status_code, 200)

        for indice in range(10):
            otro = Pedido.objects.create(
                user=self.ana, estado='PENDIENTE', total=Decimal('10'), condicion_pago=self.pago)
            PedidoItem.objects.create(
                pedido=otro, articulo=self.articulo, cantidad=Decimal('1'),
                precio_unitario=Decimal('10'))
            for _ in range(3):
                PedidoNota.objects.create(
                    pedido=otro, autor=self.staff, autor_nombre='staff', texto=f'n{indice}')
        with CaptureQueriesContext(connection) as muchas:
            self.assertEqual(self.api.get('/api/staff/pedidos/', {'page_size': 5}).status_code, 200)

        self.assertEqual(len(pocas), len(muchas))

    def test_no_se_filtra_al_cliente(self):
        self._nota('Solo la ve el equipo')
        cliente_api = APIClient()
        cliente_api.force_authenticate(self.ana)
        listado = cliente_api.get('/api/pedidos/')
        detalle = cliente_api.get(f'/api/pedidos/{self.pedido.id}/')
        self.assertEqual(listado.status_code, 200)
        self.assertEqual(detalle.status_code, 200)
        for response in (listado, detalle):
            contenido = str(response.data)
            self.assertNotIn('notas', contenido)
            self.assertNotIn('Solo la ve el equipo', contenido)
