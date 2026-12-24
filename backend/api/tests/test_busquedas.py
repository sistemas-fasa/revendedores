"""Registro de búsquedas: solo se guarda la búsqueda completa."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import AnonymousUser, User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import Articulos, Busqueda, Cliente, FormaPago, Localidades
from api.services.busquedas import decidir, registrar_busqueda


def _momento(minutos=0, segundos=0):
    base = timezone.make_aware(datetime(2026, 1, 15, 10, 0, 0))
    return base + timedelta(minutes=minutos, seconds=segundos)


def _articulo(clave, nombre='Producto'):
    return Articulos.objects.create(
        clave=clave, nombre=nombre, unidad='UN', peso=1,
        pblret1=Decimal('10'), pblrep1=Decimal('20'),
        pblret4=Decimal('10'), pblrep4=Decimal('20'),
        ultact=date.today(), visible='S', descripcion=nombre,
    )


class DecidirTests(SimpleTestCase):
    def test_extender_completa(self):
        self.assertEqual(decidir('chapa', 'chapa t101'), 'completar')
        self.assertEqual(decidir('chap', 'chapa'), 'completar')

    def test_borrar_conserva(self):
        self.assertEqual(decidir('chapa t101', 'chapa'), 'conservar')
        self.assertEqual(decidir('chapa', 'cha'), 'conservar')

    def test_igual_conserva(self):
        self.assertEqual(decidir('chapa', 'chapa'), 'conservar')

    def test_distinta_crea(self):
        self.assertEqual(decidir('chapa', 'cable'), 'crear')
        self.assertEqual(decidir('chapa t101', 'chapa 27'), 'crear')

    def test_mayusculas_no_importan(self):
        self.assertEqual(decidir('Chapa', 'CHAPA T101'), 'completar')
        self.assertEqual(decidir('CHAPA T101', 'chapa'), 'conservar')

    def test_acentos_no_importan(self):
        self.assertEqual(decidir('caño', 'CANO 1/2'), 'completar')
        self.assertEqual(decidir('CAÑO 1/2', 'cano'), 'conservar')

    def test_espacios_de_mas_no_importan(self):
        self.assertEqual(decidir('  chapa   t101 ', 'chapa t101'), 'conservar')
        self.assertEqual(decidir('chapa', '  chapa   t101  '), 'completar')

    def test_sin_anterior_crea(self):
        self.assertEqual(decidir(None, 'chapa'), 'crear')
        self.assertEqual(decidir('', 'chapa'), 'crear')


class RegistrarBusquedaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='busca-user')
        self.otro = User.objects.create_user(username='busca-otro')

    def _filas(self, user=None):
        return list(
            Busqueda.objects.filter(user=user or self.user)
            .order_by('id')
            .values_list('query', 'timestamp')
        )

    def test_guarda_con_espacios_simples_y_respeta_mayusculas_y_acentos(self):
        ahora = _momento()
        registrar_busqueda(self.user, '  Chapa   Caño   1/2" ', ahora=ahora)

        self.assertEqual(self._filas(), [('Chapa Caño 1/2"', ahora)])

    def test_menos_de_tres_caracteres_no_guarda(self):
        ahora = _momento()
        for texto in ('', '   ', 'a', 'ab', ' a  ', '%_'):
            registrar_busqueda(self.user, texto, ahora=ahora)

        self.assertEqual(self._filas(), [])

    def test_menos_de_tres_caracteres_no_modifica_la_anterior(self):
        t0 = _momento()
        registrar_busqueda(self.user, 'chapa', ahora=t0)
        registrar_busqueda(self.user, 'ch', ahora=_momento(segundos=10))

        self.assertEqual(self._filas(), [('chapa', t0)])

    def test_escribir_la_busqueda_completa_deja_una_sola_fila(self):
        for texto, momento in (
            ('cha', _momento(segundos=0)),
            ('chap', _momento(segundos=5)),
            ('chapa', _momento(segundos=10)),
            ('chapa t101', _momento(segundos=15)),
        ):
            registrar_busqueda(self.user, texto, ahora=momento)

        self.assertEqual(self._filas(), [('chapa t101', _momento(segundos=15))])

    def test_borrar_conserva_el_texto_y_actualiza_la_hora(self):
        registrar_busqueda(self.user, 'chapa t101', ahora=_momento(segundos=0))
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=10))
        registrar_busqueda(self.user, 'cha', ahora=_momento(segundos=20))

        self.assertEqual(self._filas(), [('chapa t101', _momento(segundos=20))])

    def test_borrar_y_escribir_otra_cosa_crea_otra_fila(self):
        registrar_busqueda(self.user, 'chapa t101', ahora=_momento(segundos=0))
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=10))
        registrar_busqueda(self.user, 'chapa 27', ahora=_momento(segundos=20))

        self.assertEqual(
            [query for query, _ in self._filas()],
            ['chapa t101', 'chapa 27'],
        )

    def test_repetir_dentro_de_dos_minutos_actualiza_la_hora(self):
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=0))
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=90))

        self.assertEqual(self._filas(), [('chapa', _momento(segundos=90))])

    def test_dos_minutos_exactos_sigue_siendo_la_misma(self):
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=0))
        registrar_busqueda(self.user, 'chapa', ahora=_momento(minutos=2))

        self.assertEqual(self._filas(), [('chapa', _momento(minutos=2))])

    def test_pasados_dos_minutos_crea_otra_fila(self):
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=0))
        registrar_busqueda(
            self.user, 'chapa', ahora=_momento(minutos=2, segundos=1))

        self.assertEqual(
            self._filas(),
            [('chapa', _momento(segundos=0)),
             ('chapa', _momento(minutos=2, segundos=1))],
        )

    def test_el_limite_se_cuenta_desde_la_ultima_actividad(self):
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=0))
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=90))
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=180))

        self.assertEqual(self._filas(), [('chapa', _momento(segundos=180))])

        registrar_busqueda(
            self.user, 'chapa', ahora=_momento(segundos=301))
        self.assertEqual(len(self._filas()), 2)

    def test_busqueda_anterior_con_fecha_posterior_crea_fila(self):
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=10))
        registrar_busqueda(self.user, 'chapa', ahora=_momento(segundos=0))

        self.assertEqual(
            [query for query, _ in self._filas()], ['chapa', 'chapa'])

    def test_dos_filas_con_la_misma_hora_usa_la_ultima_por_id(self):
        ahora = _momento()
        primera = Busqueda.objects.create(user=self.user, query='chapa')
        segunda = Busqueda.objects.create(user=self.user, query='cable')
        Busqueda.objects.filter(pk__in=[primera.pk, segunda.pk]).update(
            timestamp=ahora)

        registrar_busqueda(
            self.user, 'cable x', ahora=_momento(segundos=10))

        self.assertEqual(
            self._filas(),
            [('chapa', ahora), ('cable x', _momento(segundos=10))],
        )

    def test_no_modifica_busquedas_de_otro_usuario(self):
        ahora = _momento()
        registrar_busqueda(self.user, 'chapa', ahora=ahora)
        registrar_busqueda(
            self.otro, 'chapa t101', ahora=_momento(segundos=10))

        self.assertEqual(self._filas(self.user), [('chapa', ahora)])
        self.assertEqual(
            self._filas(self.otro),
            [('chapa t101', _momento(segundos=10))],
        )

    def test_anonimo_no_guarda(self):
        registrar_busqueda(None, 'chapa', ahora=_momento())
        registrar_busqueda(AnonymousUser(), 'chapa', ahora=_momento())

        self.assertEqual(Busqueda.objects.count(), 0)

    def test_texto_de_mas_de_255_caracteres_se_corta(self):
        texto = 'chapa ' + 'x' * 300
        registrar_busqueda(self.user, texto, ahora=_momento())

        fila = Busqueda.objects.get()
        self.assertEqual(len(fila.query), 255)
        self.assertTrue(fila.query.startswith('chapa '))

    def test_simbolos_se_guardan(self):
        for indice, texto in enumerate(('1/2"', '100%', 'a_b')):
            registrar_busqueda(
                self.user, texto, ahora=_momento(segundos=indice * 200))

        self.assertEqual(
            [query for query, _ in self._filas()], ['1/2"', '100%', 'a_b'])

    def test_si_falla_el_guardado_no_lanza_y_registra_error(self):
        with mock.patch.object(
            Busqueda.objects, 'filter', side_effect=Exception('boom')
        ), mock.patch('api.services.busquedas.logger.exception') as log:
            registrar_busqueda(self.user, 'chapa', ahora=_momento())

        log.assert_called_once()


class BusquedaEndpointTests(TestCase):
    def setUp(self):
        localidad = Localidades.objects.create(codigo='8899', nombre='Localidad')
        pago = FormaPago.objects.create(
            id='00', nombre='Contado', descuento=0, punitorio=0)
        self.user = User.objects.create_user(username='busca-ep')
        self.otro = User.objects.create_user(username='busca-ep-otro')
        for usuario, numero in ((self.user, '80001'), (self.otro, '80002')):
            Cliente.objects.create(
                user=usuario, numero_cliente=numero,
                nombre=f'Cliente {numero}', lista_precio='1',
                codigo_localidad=localidad, condicion_pago=pago,
                tipo_responsable_iva='C',
            )
        _articulo('CHAPA1', 'CHAPA T101')
        _articulo('CHAPA2', 'CHAPA T101 GALVANIZADA')
        _articulo('CHAPA3', 'CHAPA T101 NEGRA')
        _articulo('CABLE1', 'CABLE 2X1')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def _buscar(self, texto, **extra):
        params = {'search': texto, 'page_size': 100}
        params.update(extra)
        response = self.api.get('/api/articulos/', params)
        self.assertEqual(response.status_code, 200)
        return response

    def _queries(self, user=None):
        return list(
            Busqueda.objects.filter(user=user or self.user)
            .order_by('id')
            .values_list('query', flat=True)
        )

    def test_escribir_chapa_t101_deja_una_sola_fila(self):
        for texto in ('cha', 'chap', 'chapa', 'chapa t101'):
            self._buscar(texto)

        self.assertEqual(self._queries(), ['chapa t101'])

    def test_borrar_deja_la_busqueda_completa(self):
        self._buscar('chapa t101')
        for texto in ('chapa', 'cha', 'ch'):
            self._buscar(texto)

        self.assertEqual(self._queries(), ['chapa t101'])

    def test_cable_despues_crea_otra_fila(self):
        self._buscar('chapa t101')
        self._buscar('cable')

        self.assertEqual(self._queries(), ['chapa t101', 'cable'])

    def test_borrar_y_escribir_otra_cosa_deja_dos_filas(self):
        for texto in ('chapa t101', 'chapa', 'chapa 27'):
            self._buscar(texto)

        self.assertEqual(self._queries(), ['chapa t101', 'chapa 27'])

    def test_repetir_dentro_de_dos_minutos_no_agrega_filas_y_actualiza_hora(self):
        self._buscar('chapa')
        Busqueda.objects.filter(user=self.user).update(
            timestamp=timezone.now() - timedelta(seconds=30))
        antes = Busqueda.objects.get(user=self.user)
        self._buscar('chapa')
        despues = Busqueda.objects.get(user=self.user)

        self.assertEqual(antes.pk, despues.pk)
        self.assertEqual(self._queries(), ['chapa'])
        self.assertGreater(despues.timestamp, antes.timestamp)

    def test_pasados_dos_minutos_agrega_otra_fila(self):
        self._buscar('chapa')
        Busqueda.objects.filter(user=self.user).update(
            timestamp=timezone.now() - timedelta(minutes=3))

        self._buscar('chapa')

        self.assertEqual(self._queries(), ['chapa', 'chapa'])

    def test_pagina_2_o_siguiente_no_guarda(self):
        for pagina in ('2', '3'):
            self._buscar('chapa', page=pagina, page_size=1)
            self.assertEqual(self._queries(), [], pagina)

    def test_page_1_y_sin_page_guardan(self):
        self._buscar('chapa', page=1)
        self.assertEqual(self._queries(), ['chapa'])

        Busqueda.objects.all().delete()
        self._buscar('chapa', page='')
        self.assertEqual(self._queries(), ['chapa'])

        Busqueda.objects.all().delete()
        self._buscar('chapa')
        self.assertEqual(self._queries(), ['chapa'])

    def test_uno_y_dos_caracteres_no_guardan_ni_modifican_la_anterior(self):
        self._buscar('chapa')
        fila = Busqueda.objects.get(user=self.user)

        self._buscar('ch')
        self._buscar('c')

        self.assertEqual(self._queries(), ['chapa'])
        actual = Busqueda.objects.get(user=self.user)
        self.assertEqual(actual.timestamp, fila.timestamp)

    def test_no_modifica_busquedas_de_otro_usuario(self):
        Busqueda.objects.create(user=self.otro, query='cable')
        self._buscar('chapa t101')

        self.assertEqual(self._queries(self.user), ['chapa t101'])
        self.assertEqual(self._queries(self.otro), ['cable'])

    def test_anonimo_no_guarda(self):
        anonimo = APIClient()
        response = anonimo.get(
            '/api/articulos/', {'search': 'chapa', 'page_size': 100})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(Busqueda.objects.count(), 0)

    def test_texto_de_mas_de_255_caracteres_responde_200_y_se_corta(self):
        self._buscar('chapa ' + 'x' * 300)

        fila = Busqueda.objects.get(user=self.user)
        self.assertEqual(len(fila.query), 255)

    def test_si_falla_el_guardado_responde_200_con_los_mismos_resultados(self):
        normal = self._buscar('chapa')
        claves_normales = [r['clave'] for r in normal.data['results']]
        self.assertTrue(claves_normales)
        Busqueda.objects.all().delete()

        with mock.patch(
            'api.views.registrar_busqueda', side_effect=Exception('boom')
        ), mock.patch('api.views.logger.exception'):
            response = self.api.get(
                '/api/articulos/', {'search': 'chapa', 'page_size': 100})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [r['clave'] for r in response.data['results']],
            claves_normales,
        )
        self.assertEqual(Busqueda.objects.count(), 0)

    def test_los_resultados_no_cambian_al_guardar_las_busquedas(self):
        primera = self._buscar('chapa t101')
        claves = [r['clave'] for r in primera.data['results']]
        self.assertIn('CHAPA1', claves)

        for texto in ('cha', 'chap', 'chapa', 'chapa t101'):
            respuesta = self._buscar(texto)
            if texto == 'chapa t101':
                self.assertEqual(
                    [r['clave'] for r in respuesta.data['results']],
                    claves,
                )
