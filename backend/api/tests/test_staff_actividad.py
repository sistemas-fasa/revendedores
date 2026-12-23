"""Actividad del cliente para el panel de staff."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from api.models import (
    ArticuloVista,
    Articulos,
    Busqueda,
    Cliente,
    ConsultaPrecio,
    ExportEvent,
    FormaPago,
    Localidades,
    ProductoAbierto,
    RegistroSesion,
)
from api.services.actividad_staff import obtener_actividad

TZ_AR = ZoneInfo('America/Argentina/Buenos_Aires')


def _momento(anio, mes, dia, hora, minuto):
    return datetime(anio, mes, dia, hora, minuto, tzinfo=TZ_AR)


class ActividadStaffTests(TestCase):
    def setUp(self):
        self.localidad = Localidades.objects.create(codigo='0001', nombre='Posadas')
        self.pago = FormaPago.objects.create(id='00', nombre='Contado')
        self.staff = User.objects.create_user(username='staff', is_staff=True)
        self.user = User.objects.create_user(
            username='ana', email='ana@example.com', first_name='Ana', last_name='Perez')
        self.cliente = self._cliente(self.user, '00040', 'Ana Perez')
        self.otro = User.objects.create_user(username='bruno')
        self.otro_cliente = self._cliente(self.otro, '00041', 'Bruno Diaz')
        self.articulo = Articulos.objects.create(
            clave='0300106', nombre='Martillo', unidad='UN', peso=1,
            pblret1=Decimal('10'), pblrep1=Decimal('20'),
            pblret4=Decimal('10'), pblrep4=Decimal('20'),
            ultact=date.today(), visible='S', descripcion='Martillo de acero',
        )
        self.url = f'/api/staff/clientes/{self.cliente.id}/actividad/'
        self.api = APIClient()
        self.api.force_authenticate(self.staff)

    def _cliente(self, user, numero, nombre):
        return Cliente.objects.create(
            user=user, numero_cliente=numero, nombre=nombre, lista_precio='1',
            codigo_localidad=self.localidad, condicion_pago=self.pago,
            tipo_responsable_iva='C',
        )

    def _ingreso(self, user, cuando, ua='Mozilla/5.0 (Windows NT 10.0)'):
        return RegistroSesion.objects.create(
            usuario=user, inicio_sesion=cuando, user_agent=ua)

    def _busqueda(self, user, texto, cuando):
        fila = Busqueda.objects.create(user=user, query=texto)
        Busqueda.objects.filter(pk=fila.pk).update(timestamp=cuando)
        return fila

    def _producto(self, user, cliente, cuando, veces=1):
        return ProductoAbierto.objects.create(
            usuario=user, cliente=cliente, articulo=self.articulo,
            tipo='detalle', fecha=cuando.date(), veces=veces,
            primera_vez=cuando, ultima_vez=cuando,
        )

    def _vista(self, user, cliente, cuando, tipo='oferta'):
        fila = ArticuloVista.objects.create(
            usuario=user, cliente=cliente, tipo=tipo)
        ArticuloVista.objects.filter(pk=fila.pk).update(fecha_hora=cuando)
        return fila

    def _consulta(self, user, cuando):
        fila = ConsultaPrecio.objects.create(usuario=user, articulo=self.articulo)
        ConsultaPrecio.objects.filter(pk=fila.pk).update(fecha_hora=cuando)
        return fila

    def _descarga(self, user, cuando, total=340):
        fila = ExportEvent.objects.create(
            usuario=user, tipo='favoritos', total_items=total)
        ExportEvent.objects.filter(pk=fila.pk).update(fecha_hora=cuando)
        return fila

    def _todo(self, user, cliente, base):
        self._ingreso(user, base)
        self._busqueda(user, 'clavo', base)
        self._producto(user, cliente, base, veces=3)
        self._vista(user, cliente, base)
        self._consulta(user, base)
        self._descarga(user, base)

    def test_anonimo_401_y_cliente_403(self):
        anonimo = APIClient()
        self.assertEqual(anonimo.get(self.url).status_code, 401)

        cliente_api = APIClient()
        cliente_api.force_authenticate(self.user)
        self.assertEqual(cliente_api.get(self.url).status_code, 403)

    def test_cliente_inexistente_404_con_mensaje(self):
        response = self.api.get('/api/staff/clientes/999999/actividad/')
        self.assertEqual(response.status_code, 404)
        self.assertIn('error', response.data)
        self.assertIn('no encontrado', response.data['error'].lower())

    def test_cliente_sin_actividad(self):
        response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'], [])
        self.assertIsNone(response.data['siguiente'])

    def test_une_las_seis_fuentes_sin_mezclar_otros_clientes(self):
        base = _momento(2026, 3, 10, 12, 0)
        self._todo(self.user, self.cliente, base)
        self._busqueda(self.otro, 'no debe aparecer', base)

        response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200)
        eventos = response.data['results']
        self.assertEqual(len(eventos), 6)
        self.assertEqual(
            {evento['subtipo'] for evento in eventos},
            {'ingreso', 'busqueda', 'producto', 'ofertas', 'consulta_precio', 'descarga'},
        )
        self.assertEqual({evento['cliente']['id'] for evento in eventos}, {self.cliente.id})
        self.assertNotIn('no debe aparecer', [e['titulo'] for e in eventos])
        self.assertEqual(
            {evento['tipo'] for evento in eventos}, {'ingreso', 'visto', 'descarga'})

    def test_textos_en_castellano(self):
        base = _momento(2026, 3, 10, 12, 0)
        self._ingreso(self.user, base, ua='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)')
        self._ingreso(self.user, base + timedelta(minutes=1), ua='Mozilla/5.0 (Windows NT 10.0)')
        self._busqueda(self.user, 'clavo', base + timedelta(minutes=2))
        self._producto(self.user, self.cliente, base + timedelta(minutes=3), veces=3)
        self._vista(self.user, self.cliente, base + timedelta(minutes=4), tipo='discontinuado')
        self._consulta(self.user, base + timedelta(minutes=5))
        self._descarga(self.user, base + timedelta(minutes=6), total=340)

        eventos = self.api.get(self.url).data['results']
        titulos = [evento['titulo'] for evento in eventos]
        self.assertIn('Ingresó desde el celular', titulos)
        self.assertIn('Ingresó desde la computadora', titulos)
        self.assertIn('Buscó «clavo»', titulos)
        self.assertIn('Abrió Martillo', titulos)
        self.assertIn('Vio la lista de Discontinuados', titulos)
        self.assertIn('Consultó el precio de Martillo', titulos)
        self.assertIn('Descargó la lista', titulos)
        producto = next(e for e in eventos if e['subtipo'] == 'producto')
        self.assertEqual(producto['detalle'], '3 veces')
        self.assertEqual(producto['articulo'], {'clave': '0300106', 'nombre': 'Martillo'})
        descarga = next(e for e in eventos if e['subtipo'] == 'descarga')
        self.assertEqual(descarga['detalle'], '340 artículos')

    def test_orden_descendente_por_fecha(self):
        for indice in range(5):
            self._busqueda(self.user, f'tema {indice}', _momento(2026, 3, 10, 10, indice))
        fechas = [e['fecha_hora'] for e in self.api.get(self.url).data['results']]
        self.assertEqual(fechas, sorted(fechas, reverse=True))

    def test_filtros_por_tipo(self):
        base = _momento(2026, 3, 10, 12, 0)
        self._todo(self.user, self.cliente, base)

        solo_visto = self.api.get(self.url, {'tipo': 'visto'}).data['results']
        self.assertEqual(
            {e['subtipo'] for e in solo_visto},
            {'busqueda', 'producto', 'ofertas', 'consulta_precio'},
        )

        solo_busqueda = self.api.get(self.url, {'tipo': 'busqueda'}).data['results']
        self.assertEqual([e['subtipo'] for e in solo_busqueda], ['busqueda'])

        solo_descarga = self.api.get(self.url, {'tipo': 'descarga'}).data['results']
        self.assertEqual([e['subtipo'] for e in solo_descarga], ['descarga'])

        solo_ingreso = self.api.get(self.url, {'tipo': 'ingreso'}).data['results']
        self.assertEqual([e['subtipo'] for e in solo_ingreso], ['ingreso'])

        solo_ofertas = self.api.get(self.url, {'tipo': 'ofertas'}).data['results']
        self.assertEqual([e['subtipo'] for e in solo_ofertas], ['ofertas'])

    def test_cursor_no_pierde_ni_repite_eventos_de_igual_hora(self):
        base = _momento(2026, 3, 10, 12, 0)
        # Nueve eventos de fuentes distintas, todos con la misma fecha y hora.
        for _ in range(3):
            self._busqueda(self.user, 'clavo', base)
        for _ in range(2):
            self._consulta(self.user, base)
        for _ in range(2):
            self._descarga(self.user, base)
        self._ingreso(self.user, base)
        self._vista(self.user, self.cliente, base)

        vistos = []
        cursor = None
        paginas = 0
        while True:
            params = {'limite': 2}
            if cursor:
                params['antes_de'] = cursor
            data = self.api.get(self.url, params).data
            vistos.extend(e['id'] for e in data['results'])
            paginas += 1
            cursor = data['siguiente']
            if not cursor:
                break
            self.assertLess(paginas, 20)

        self.assertEqual(len(vistos), 9)
        self.assertEqual(len(set(vistos)), 9)
        self.assertGreater(paginas, 1)

    def test_limites_de_dia_en_hora_de_argentina(self):
        self._busqueda(self.user, 'antes', _momento(2026, 3, 9, 23, 30))
        self._busqueda(self.user, 'madrugada', _momento(2026, 3, 10, 0, 30))
        self._busqueda(self.user, 'noche', _momento(2026, 3, 10, 23, 30))
        self._busqueda(self.user, 'siguiente', _momento(2026, 3, 11, 0, 30))

        response = self.api.get(self.url, {'desde': '2026-03-10', 'hasta': '2026-03-10'})
        titulos = [e['titulo'] for e in response.data['results']]
        self.assertEqual(titulos, ['Buscó «noche»', 'Buscó «madrugada»'])

    def test_consultas_constantes(self):
        base = _momento(2026, 3, 10, 12, 0)
        self._todo(self.user, self.cliente, base)
        with CaptureQueriesContext(connection) as pocas:
            obtener_actividad(usuario_id=self.user.id, limite=10)

        for indice in range(15):
            self._busqueda(self.user, f'q{indice}', base + timedelta(minutes=indice))
            self._descarga(self.user, base + timedelta(minutes=indice))
        with CaptureQueriesContext(connection) as muchas:
            obtener_actividad(usuario_id=self.user.id, limite=10)

        self.assertEqual(len(pocas), len(muchas))

    def test_parametros_invalidos_400(self):
        casos = [
            {'tipo': 'inexistente'},
            {'desde': '2026-13-01'},
            {'hasta': 'mañana'},
            {'antes_de': 'ayer'},
            {'limite': 'muchos'},
            {'limite': '0'},
            {'limite': '-3'},
        ]
        for params in casos:
            self.assertEqual(self.api.get(self.url, params).status_code, 400, params)

    def test_limite_tope_100(self):
        base = _momento(2026, 3, 10, 12, 0)
        Busqueda.objects.bulk_create([
            Busqueda(user=self.user, query=f'q{indice}', timestamp=base)
            for indice in range(105)
        ])
        Busqueda.objects.update(timestamp=base)
        data = self.api.get(self.url, {'limite': 500}).data
        self.assertEqual(len(data['results']), 100)
        self.assertIsNotNone(data['siguiente'])

    # --- Actividad general (/api/staff/actividad/) ---

    def test_general_permisos_401_y_403(self):
        url = '/api/staff/actividad/'
        self.assertEqual(APIClient().get(url).status_code, 401)
        cliente_api = APIClient()
        cliente_api.force_authenticate(self.user)
        self.assertEqual(cliente_api.get(url).status_code, 403)
        self.assertEqual(APIClient().get('/api/staff/actividad/resumen/').status_code, 401)
        self.assertEqual(cliente_api.get('/api/staff/actividad/resumen/').status_code, 403)

    def test_general_excluye_staff_por_defecto_y_lo_suma_con_incluir_staff(self):
        base = _momento(2026, 3, 10, 12, 0)
        self._busqueda(self.user, 'del cliente', base)
        self._busqueda(self.staff, 'del staff', base)
        url = '/api/staff/actividad/'

        titulos = [e['titulo'] for e in self.api.get(url).data['results']]
        self.assertIn('Buscó «del cliente»', titulos)
        self.assertNotIn('Buscó «del staff»', titulos)

        titulos = [e['titulo'] for e in self.api.get(url, {'incluir_staff': 1}).data['results']]
        self.assertIn('Buscó «del cliente»', titulos)
        self.assertIn('Buscó «del staff»', titulos)

    def test_general_filtra_por_cliente_y_tipo(self):
        base = _momento(2026, 3, 10, 12, 0)
        self._todo(self.user, self.cliente, base)
        self._busqueda(self.otro, 'de otro', base)
        url = '/api/staff/actividad/'

        eventos = self.api.get(url, {'cliente': self.cliente.id}).data['results']
        self.assertEqual(len(eventos), 6)
        self.assertEqual({e['cliente']['id'] for e in eventos}, {self.cliente.id})

        ingresos = self.api.get(
            url, {'cliente': self.cliente.id, 'tipo': 'ingreso'}).data['results']
        self.assertEqual([e['subtipo'] for e in ingresos], ['ingreso'])

        self.assertEqual(self.api.get(url, {'cliente': 'abc'}).status_code, 400)

    def test_general_cada_evento_trae_el_cliente(self):
        base = _momento(2026, 3, 10, 12, 0)
        self._todo(self.user, self.cliente, base)
        eventos = self.api.get('/api/staff/actividad/').data['results']
        for evento in eventos:
            self.assertEqual(evento['cliente']['id'], self.cliente.id)
            self.assertEqual(evento['cliente']['numero_cliente'], '00040')

    def test_resumen_del_dia_en_hora_de_argentina(self):
        # 20:59 y 23:59 del 10/03; 21:30 del 09/03 (día anterior) y un staff.
        self._ingreso(self.user, _momento(2026, 3, 10, 20, 59))
        self._ingreso(self.user, _momento(2026, 3, 10, 23, 59))
        self._ingreso(self.user, _momento(2026, 3, 9, 21, 30))
        self._ingreso(self.staff, _momento(2026, 3, 10, 12, 0))
        self._descarga(self.user, _momento(2026, 3, 10, 21, 30))
        self._descarga(self.staff, _momento(2026, 3, 10, 12, 0))

        data = self.api.get('/api/staff/actividad/resumen/', {'dia': '2026-03-10'}).data
        self.assertEqual(data['dia'], '2026-03-10')
        self.assertEqual(data['clientes'], 1)
        self.assertEqual(data['ingresos'], 2)
        self.assertEqual(data['descargas'], 1)

    def test_resumen_sin_actividad_y_dia_invalido(self):
        data = self.api.get(
            '/api/staff/actividad/resumen/', {'dia': '2026-03-10'}).data
        self.assertEqual(data, {'dia': '2026-03-10', 'clientes': 0, 'ingresos': 0, 'descargas': 0})
        self.assertEqual(
            self.api.get('/api/staff/actividad/resumen/', {'dia': '2026-13-01'}).status_code, 400)
