"""Clientes del staff: búsqueda, filtros y alta sin usuarios huérfanos."""
from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import Cliente, FormaPago, Localidades, RegistroSesion


class StaffClientesTests(TestCase):
    def setUp(self):
        self.localidad = Localidades.objects.create(codigo='0001', nombre='Posadas')
        self.otra_localidad = Localidades.objects.create(codigo='0002', nombre='Garupá')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado')
        self.staff = User.objects.create_user(username='staff', is_staff=True)
        self.ana = User.objects.create_user(
            username='ana', email='ana@example.com', first_name='Ana', last_name='Perez')
        self.ana_cliente = self._cliente(self.ana, '00040', 'Ferretería Ana')
        self.bruno = User.objects.create_user(
            username='bruno', email='bruno@example.com', first_name='Bruno', last_name='Diaz')
        self.bruno_cliente = self._cliente(self.bruno, '00041', 'Ferretería Bruno')
        self.bruno.is_active = False
        self.bruno.save(update_fields=['is_active'])
        self.url = '/api/staff/clientes/'
        self.api = APIClient()
        self.api.force_authenticate(self.staff)

    def _cliente(self, user, numero, nombre):
        return Cliente.objects.create(
            user=user, numero_cliente=numero, nombre=nombre, lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago,
            tipo_responsable_iva='C',
        )

    def _datos_alta(self, **cambios):
        datos = {
            'username': 'nuevo', 'email': 'nuevo@example.com', 'password': 'secreto123',
            'first_name': 'Nuevo', 'last_name': 'Cliente', 'numero_cliente': '00042',
            'nombre': 'Ferretería Nueva', 'lista_precio': '1',
            'codigo_localidad': self.localidad.codigo, 'condicion_pago': self.pago.id,
            'tipo_responsable_iva': 'C',
        }
        datos.update(cambios)
        return datos

    def test_anonimo_401_y_cliente_403(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        cliente_api = APIClient()
        cliente_api.force_authenticate(self.ana)
        self.assertEqual(cliente_api.get(self.url).status_code, 403)

    def test_buscar_por_nombre_numero_usuario_nombre_apellido_y_email(self):
        def ids(buscar):
            data = self.api.get(self.url, {'buscar': buscar}).data
            return [c['id'] for c in data['results']]

        self.assertEqual(ids('Ferretería Ana'), [self.ana_cliente.id])
        self.assertEqual(ids('00040'), [self.ana_cliente.id])
        self.assertEqual(ids('ana'), [self.ana_cliente.id])
        self.assertEqual(ids('Ana Perez'), [self.ana_cliente.id])
        self.assertEqual(ids('Perez Ana'), [self.ana_cliente.id])
        self.assertEqual(ids('ana@example.com'), [self.ana_cliente.id])
        self.assertEqual(ids('no existe'), [])

    def test_filtro_activos(self):
        def ids(activos):
            data = self.api.get(self.url, {'activos': activos}).data
            return {c['id'] for c in data['results']}

        self.assertEqual(ids('1'), {self.ana_cliente.id})
        self.assertEqual(ids('0'), {self.bruno_cliente.id})
        todos = {c['id'] for c in self.api.get(self.url).data['results']}
        self.assertEqual(todos, {self.ana_cliente.id, self.bruno_cliente.id})

    def test_page_size_tope_100(self):
        data = self.api.get(self.url, {'page_size': 500}).data
        self.assertEqual(data['pagination']['page_size'], 100)

    def test_filtros_actuales_siguen_funcionando(self):
        data = self.api.get(self.url, {'nombre': 'Ana'}).data
        self.assertEqual([c['id'] for c in data['results']], [self.ana_cliente.id])
        data = self.api.get(self.url, {'numero_cliente': '00041'}).data
        self.assertEqual([c['id'] for c in data['results']], [self.bruno_cliente.id])
        data = self.api.get(self.url, {'usuario': 'ana'}).data
        self.assertEqual([c['id'] for c in data['results']], [self.ana_cliente.id])

    def test_alta_con_localidad_inexistente_no_deja_usuario(self):
        response = self.api.post(
            self.url, self._datos_alta(codigo_localidad='9999'), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('Localidad', response.data['error'])
        self.assertFalse(User.objects.filter(username='nuevo').exists())

    def test_alta_con_forma_de_pago_inexistente_no_deja_usuario(self):
        response = self.api.post(
            self.url, self._datos_alta(condicion_pago='99'), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('pago', response.data['error'].lower())
        self.assertFalse(User.objects.filter(username='nuevo').exists())

    def test_alta_valida_crea_usuario_y_cliente(self):
        response = self.api.post(self.url, self._datos_alta(), format='json')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username='nuevo')
        self.assertEqual(user.cliente.numero_cliente, '00042')

    def test_alta_duplicados_400(self):
        self.assertEqual(self.api.post(
            self.url, self._datos_alta(username='ana'), format='json').status_code, 400)
        self.assertEqual(self.api.post(
            self.url, self._datos_alta(email='ana@example.com'), format='json').status_code, 400)
        self.assertEqual(self.api.post(
            self.url, self._datos_alta(numero_cliente='00040'), format='json').status_code, 400)
        self.assertFalse(User.objects.filter(username='nuevo').exists())

    def test_detalle_inexistente_404(self):
        response = self.api.get(f'{self.url}999999/')
        self.assertEqual(response.status_code, 404)
        self.assertIn('error', response.data)

    def _sesion(self, user, cuando):
        return RegistroSesion.objects.create(usuario=user, inicio_sesion=cuando)

    def test_ultimo_ingreso_usa_la_sesion_mas_reciente(self):
        ahora = timezone.now()
        self._sesion(self.ana, ahora - timedelta(days=2))
        ultima = self._sesion(self.ana, ahora - timedelta(hours=1))

        detalle = self.api.get(f'{self.url}{self.ana_cliente.id}/').data
        self.assertEqual(datetime.fromisoformat(detalle['ultimo_ingreso']), ultima.inicio_sesion)
        self.assertIsNone(detalle['last_login'])  # se conserva el campo

        lista = self.api.get(self.url, {'buscar': 'ana'}).data['results'][0]
        self.assertEqual(datetime.fromisoformat(lista['ultimo_ingreso']), ultima.inicio_sesion)

    def test_ultimo_ingreso_toma_el_mayor_entre_login_y_sesion(self):
        ahora = timezone.now()
        self._sesion(self.ana, ahora - timedelta(days=3))
        self.ana.last_login = ahora - timedelta(minutes=5)
        self.ana.save(update_fields=['last_login'])

        detalle = self.api.get(f'{self.url}{self.ana_cliente.id}/').data
        self.assertEqual(datetime.fromisoformat(detalle['ultimo_ingreso']), self.ana.last_login)
        lista = self.api.get(self.url, {'buscar': 'ana'}).data['results'][0]
        self.assertEqual(datetime.fromisoformat(lista['ultimo_ingreso']), self.ana.last_login)

    def test_ultimo_ingreso_nulo_si_nunca_ingreso_y_no_usa_date_joined(self):
        detalle = self.api.get(f'{self.url}{self.bruno_cliente.id}/').data
        self.assertIsNone(detalle['ultimo_ingreso'])
        self.assertTrue(detalle['date_joined'])
        lista = self.api.get(self.url, {'buscar': 'bruno'}).data['results'][0]
        self.assertIsNone(lista['ultimo_ingreso'])

    def test_lista_no_hace_consultas_por_fila(self):
        with CaptureQueriesContext(connection) as una_fila:
            self.api.get(self.url, {'buscar': 'ana'})
        with CaptureQueriesContext(connection) as dos_filas:
            self.api.get(self.url)
        self.assertEqual(len(una_fila.captured_queries), len(dos_filas.captured_queries))
