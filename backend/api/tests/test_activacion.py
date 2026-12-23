"""Tests de la activación contra el padrón del ERP con CUIT/DNI.

El throttle de activación se relaja en este módulo (1000/hora) para no
interferir entre pruebas; el valor real (10/hora) se configura en la vista.
"""

import re
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.activacion_views import (
    MAX_ENVIOS,
    MSG_BLOQUEADO,
    ActivacionRateThrottle,
    _hash_otp,
    _validar_documento,
    _validar_otp,
)
from api.erp_clientes import MAX_CLIENTES_POR_CUIT, normalizar_codigo
from api.models import Cliente, FormaPago, Localidades, SolicitudActivacion
from api.services.vogel_whatsapp import VogelWhatsAppClient, normalize_phone_ar
from api.tests.test_registro_padron import borrar_padron, crear_tabla_padron, insertar_cliente

ActivacionRateThrottle.rate = '1000/hour'


def _crear_ficha(numero='00040', username='cliente40', password=None,
                 is_staff=False, is_superuser=False, is_active=True,
                 lista='1', loc='9999', pago='99', tipo_iva='C'):
    if password:
        user = User.objects.create_user(
            username=username, password=password, is_staff=is_staff,
            is_superuser=is_superuser, is_active=is_active)
    else:
        user = User.objects.create(
            username=username, is_staff=is_staff,
            is_superuser=is_superuser, is_active=is_active)
        user.set_unusable_password()
        user.save()
    localidad, _ = Localidades.objects.get_or_create(codigo=loc, defaults={'nombre': 'Prueba'})
    condicion, _ = FormaPago.objects.get_or_create(
        id=pago, defaults={'nombre': 'Contado', 'descuento': 0, 'punitorio': 0})
    cliente = Cliente.objects.create(
        user=user, numero_cliente=numero, nombre='Cliente Cuarenta',
        lista_precio=lista, codigo_localidad=localidad, condicion_pago=condicion,
        tipo_responsable_iva=tipo_iva,
    )
    return user, cliente


def _crear_solicitud(numero='00040', otp='123456', email='c@mail.com',
                     whatsapp='5491112345678', expira_min=10, intentos=0,
                     primer_envio_at=None, ultimo_envio_at=None):
    salt = 's' * 32
    return SolicitudActivacion.objects.create(
        numero_cliente=numero,
        email=email,
        whatsapp=whatsapp,
        codigo_hash=_hash_otp(otp, salt),
        salt=salt,
        expira_at=timezone.now() + timedelta(minutes=expira_min),
        intentos=intentos,
        ultimo_envio_at=ultimo_envio_at or timezone.now(),
        primer_envio_at=primer_envio_at or timezone.now(),
    )


def _ultimo_otp():
    return re.search(r'verificación es (\d{6})', mail.outbox[-1].body).group(1)


class PadronBase(TestCase):
    databases = {'default', 'fasa'}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        crear_tabla_padron()

    def setUp(self):
        mail.outbox.clear()
        borrar_padron()
        self.api = APIClient()

    def _padron(self, numero='00040', **kwargs):
        datos = {'zona': numero[0], 'cliente': numero[1:]}
        datos.update(kwargs)
        insertar_cliente(**datos)


class NormalizarCodigoTests(TestCase):
    def test_zfill_y_no_numerico(self):
        self.assertEqual(normalizar_codigo('40'), '00040')
        self.assertEqual(normalizar_codigo(' 00040 '), '00040')
        self.assertIsNone(normalizar_codigo('oscar'))
        self.assertIsNone(normalizar_codigo(''))


class IniciarTests(PadronBase):
    def test_codigo_inexistente_404(self):
        self._padron(numero='00041', dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '99998', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 404)

    def test_codigo_no_numerico_400(self):
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': 'oscar', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_codigo_mas_de_cinco_digitos_400(self):
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '123456', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_falta_documento_400_y_no_crea_nada(self):
        self._padron(dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cliente.objects.exists())

    def test_documento_no_coincide_400_sin_nombre_ni_cuenta(self):
        self._padron(dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '87654321'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data['code'], 'documento_no_coincide')
        self.assertNotIn('nombre', resp.data)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cliente.objects.exists())
        self.assertEqual(SolicitudActivacion.objects.get(numero_cliente='00040').intentos_documento, 1)

    def test_documento_correcto_200_con_nombre_y_sin_crear_cuenta(self):
        self._padron(nombre='Cliente Padrón', dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12.345.678'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['numero_cliente'], '00040')
        self.assertEqual(resp.data['nombre'], 'Cliente Padrón')
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cliente.objects.exists())

    def test_codigo_con_ceros_y_espacios_200(self):
        self._padron(dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': ' 40 ', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['numero_cliente'], '00040')

    def test_cuenta_con_password_409(self):
        _crear_ficha(numero='00041', username='cliente41', password='Clave12345')
        self._padron(numero='00041', dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00041', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'ya_activa')

    def test_padron_caido_503(self):
        with override_settings(ERP_CLIENTES_DB_ALIAS='default'):
            resp = self.api.post('/api/activacion/iniciar/',
                                 {'codigo_cliente': '00040', 'documento': '12345678'},
                                 format='json')
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data['code'], 'padron_no_disponible')

    def test_inhabilitado_requiere_ventas(self):
        self._padron(dni=12345678, inhabilita='2024-05-01')
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')

    def test_sin_documento_utilizable_requiere_ventas(self):
        self._padron(dni=0, cuit='')
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')

    def test_usuario_desactivado_requiere_ventas(self):
        _crear_ficha(is_active=False)
        self._padron(dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')

    def test_staff_requiere_ventas(self):
        _crear_ficha(is_staff=True)
        self._padron(dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')

    def test_superusuario_requiere_ventas(self):
        _crear_ficha(is_superuser=True)
        self._padron(dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')

    def test_user_huerfano_con_password_requiere_ventas(self):
        User.objects.create_user(username='00040', password='x')
        self._padron(dni=12345678)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')

    def test_cinco_documentos_incorrectos_bloquean_ese_numero(self):
        self._padron(dni=12345678)
        self._padron(numero='00041', dni=87654321)
        for _ in range(5):
            resp = self.api.post('/api/activacion/iniciar/',
                                 {'codigo_cliente': '00040', 'documento': '99999999'},
                                 format='json')
            self.assertEqual(resp.status_code, 400)
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.data['code'], 'bloqueado')
        # Otro número no se ve afectado.
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00041', 'documento': '87654321'}, format='json')
        self.assertEqual(resp.status_code, 200)

    def test_acierto_reinicia_el_contador_de_documento(self):
        self._padron(dni=12345678)
        for _ in range(4):
            self.api.post('/api/activacion/iniciar/',
                          {'codigo_cliente': '00040', 'documento': '99999999'}, format='json')
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(SolicitudActivacion.objects.get(numero_cliente='00040').intentos_documento, 0)
        self.api.post('/api/activacion/iniciar/',
                      {'codigo_cliente': '00040', 'documento': '99999999'}, format='json')
        self.assertEqual(SolicitudActivacion.objects.get(numero_cliente='00040').intentos_documento, 1)

    def test_cuit_compartido_no_verifica_identidad_pero_el_dni_si(self):
        self._padron(dni=12345678, cuit='20-87654321-9')
        for i in range(1, MAX_CLIENTES_POR_CUIT + 1):
            self._padron(numero=f'0004{i}', dni=0, cuit='20-87654321-9')
        # El CUIT genérico no sirve ni directo...
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '20-87654321-9'},
                             format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data['code'], 'documento_no_coincide')
        self.assertNotIn('nombre', resp.data)
        # ...ni cruzado con el DNI que contiene.
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '87654321'},
                             format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data['code'], 'documento_no_coincide')
        # El DNI propio sigue sirviendo.
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': '00040', 'documento': '12345678'},
                             format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['nombre'], 'Cliente Prueba')

    def test_validar_documento_relee_la_fila_bloqueada(self):
        self._padron(dni=12345678)
        for _ in range(5):
            self.api.post('/api/activacion/iniciar/',
                          {'codigo_cliente': '00040', 'documento': '99999999'},
                          format='json')
        registro = SolicitudActivacion.objects.get(numero_cliente='00040')
        bloqueo = registro.bloqueada_hasta
        self.assertIsNotNone(bloqueo)
        # La instancia en memoria no sabe del bloqueo; la base sí.
        desactualizada = SolicitudActivacion(
            pk=registro.pk, numero_cliente='00040',
            intentos_documento=0, bloqueada_hasta=None)
        error = _validar_documento('00040', desactualizada, '12345678',
                                   {'cuit': '', 'dni': '12345678'})
        self.assertIsNotNone(error)
        self.assertEqual(error.status_code, 429)
        # Con la fila bloqueada no se compara ni se suma.
        registro.refresh_from_db()
        self.assertEqual(registro.intentos_documento, 0)
        self.assertEqual(registro.bloqueada_hasta, bloqueo)

    def test_validar_documento_suma_sobre_el_contador_real(self):
        self._padron(dni=12345678)
        registro = SolicitudActivacion.objects.create(
            numero_cliente='00040', intentos_documento=4)
        desactualizada = SolicitudActivacion(
            pk=registro.pk, numero_cliente='00040', intentos_documento=0)
        error = _validar_documento('00040', desactualizada, '99999999',
                                   {'cuit': '', 'dni': '12345678'})
        self.assertIsNotNone(error)
        self.assertEqual(error.status_code, 400)
        registro.refresh_from_db()
        self.assertEqual(registro.intentos_documento, 0)
        self.assertIsNotNone(registro.bloqueada_hasta)


@override_settings(WHATSAPP_ENABLED=False, ACTIVACION_EMAIL_VIA_COLA=False)
class EnviarTests(PadronBase):
    def setUp(self):
        super().setUp()
        self._padron(dni=12345678)

    def _datos(self, **kwargs):
        datos = {
            'codigo_cliente': '00040',
            'documento': '12345678',
            'email': 'c@mail.com',
            'whatsapp': '11-1234-5678',
        }
        datos.update(kwargs)
        return datos

    def test_email_invalido_400(self):
        resp = self.api.post('/api/activacion/enviar/', self._datos(email='no-es-mail'),
                             format='json')
        self.assertEqual(resp.status_code, 400)

    def test_whatsapp_invalido_400(self):
        resp = self.api.post('/api/activacion/enviar/', self._datos(whatsapp='abc'), format='json')
        self.assertEqual(resp.status_code, 400)

    def test_falta_documento_400(self):
        resp = self.api.post('/api/activacion/enviar/',
                             self._datos(documento=''), format='json')
        self.assertEqual(resp.status_code, 400)

    def test_documento_no_coincide_400_no_envia_ni_guarda_contacto(self):
        resp = self.api.post('/api/activacion/enviar/',
                             self._datos(documento='99999999'), format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data['code'], 'documento_no_coincide')
        self.assertEqual(len(mail.outbox), 0)
        solicitud = SolicitudActivacion.objects.get(numero_cliente='00040')
        self.assertEqual(solicitud.email, '')
        self.assertEqual(solicitud.whatsapp, '')
        self.assertEqual(solicitud.intentos_documento, 1)

    def test_envio_ok_202_persiste_hash_y_no_crea_cuentas(self):
        users = User.objects.count()
        clientes = Cliente.objects.count()
        resp = self.api.post('/api/activacion/enviar/', self._datos(), format='json')
        self.assertEqual(resp.status_code, 202)
        self.assertEqual(resp.data['email_enmascarado'], 'c***@mail.com')
        self.assertEqual(resp.data['whatsapp_enmascarado'], '549***78')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('c@mail.com', mail.outbox[0].to)
        self.assertEqual(User.objects.count(), users)
        self.assertEqual(Cliente.objects.count(), clientes)
        solicitud = SolicitudActivacion.objects.get(numero_cliente='00040')
        self.assertEqual(len(solicitud.codigo_hash), 64)
        self.assertEqual(solicitud.email, 'c@mail.com')
        self.assertEqual(solicitud.whatsapp, '5491112345678')
        for valor in (solicitud.codigo_hash, solicitud.salt, solicitud.whatsapp_message_id):
            self.assertNotRegex(valor or 'x', r'^\d{6}$')
        self.assertEqual(solicitud.canal_email_estado, 'ENVIADO')
        # Sin WHATSAPP_ENABLED en tests, el canal queda omitido (sin error).
        self.assertEqual(solicitud.canal_whatsapp_estado, 'PENDIENTE')

    def test_cooldown_reenvio_429(self):
        self.assertEqual(self.api.post('/api/activacion/enviar/', self._datos(),
                                       format='json').status_code, 202)
        resp = self.api.post('/api/activacion/enviar/', self._datos(), format='json')
        self.assertEqual(resp.status_code, 429)
        self.assertIn('reintentar_en', resp.data)

    def test_numero_bloqueado_429(self):
        for _ in range(5):
            self.api.post('/api/activacion/iniciar/',
                          {'codigo_cliente': '00040', 'documento': '99999999'}, format='json')
        resp = self.api.post('/api/activacion/enviar/', self._datos(), format='json')
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.data['code'], 'bloqueado')

    def test_padron_caido_503(self):
        with override_settings(ERP_CLIENTES_DB_ALIAS='default'):
            resp = self.api.post('/api/activacion/enviar/', self._datos(), format='json')
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data['code'], 'padron_no_disponible')

    def test_nuevo_envio_a_otro_contacto_invalida_el_codigo_anterior(self):
        with mock.patch('api.activacion_views._generar_otp',
                        side_effect=['111111', '222222']):
            self.assertEqual(self.api.post('/api/activacion/enviar/', self._datos(),
                                           format='json').status_code, 202)
            SolicitudActivacion.objects.filter(numero_cliente='00040').update(
                ultimo_envio_at=timezone.now() - timedelta(minutes=2))
            resp = self.api.post('/api/activacion/enviar/',
                                 self._datos(email='otro@mail.com'), format='json')
            self.assertEqual(resp.status_code, 202)
        viejo = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '111111'}, format='json')
        self.assertEqual(viejo.status_code, 400)
        nuevo = self.api.post('/api/activacion/verificar/',
                              {'codigo_cliente': '00040', 'otp': '222222'}, format='json')
        self.assertEqual(nuevo.status_code, 200)

    def test_no_registra_documento_ni_codigo_en_logs(self):
        with mock.patch('api.activacion_views._generar_otp', return_value='654321'):
            with self.assertLogs('api', level='INFO') as logs:
                resp = self.api.post('/api/activacion/enviar/', self._datos(), format='json')
        self.assertEqual(resp.status_code, 202)
        salida = '\n'.join(logs.output)
        self.assertNotIn('12345678', salida)
        self.assertNotIn('654321', salida)

    def test_solicitud_consumida_sin_cuenta_activa_reabre_el_flujo(self):
        Localidades.objects.get_or_create(codigo='0001', defaults={'nombre': 'Posadas'})
        FormaPago.objects.get_or_create(
            id='00', defaults={'nombre': 'Contado', 'descuento': 0, 'punitorio': 0})
        solicitud = _crear_solicitud(ultimo_envio_at=timezone.now() - timedelta(minutes=2))
        solicitud.consumida_at = timezone.now()
        solicitud.save(update_fields=['consumida_at'])

        resp = self.api.post('/api/activacion/enviar/', self._datos(), format='json')
        self.assertEqual(resp.status_code, 202)
        solicitud.refresh_from_db()
        self.assertIsNone(solicitud.consumida_at)

        otp = _ultimo_otp()
        self.assertEqual(self.api.post('/api/activacion/verificar/',
                                       {'codigo_cliente': '00040', 'otp': otp},
                                       format='json').status_code, 200)
        resp = self.api.post('/api/activacion/confirmar/', {
            'codigo_cliente': '00040', 'otp': otp,
            'password1': 'Clave12345', 'password2': 'Clave12345',
        }, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Cliente.objects.filter(numero_cliente='00040').count(), 1)

    def _esperar_envio(self):
        SolicitudActivacion.objects.filter(numero_cliente='00040').update(
            ultimo_envio_at=timezone.now() - timedelta(minutes=2))

    def test_maximo_seis_envios_por_numero_en_24h(self):
        for _ in range(3):
            self._esperar_envio()
            self.assertEqual(self.api.post('/api/activacion/enviar/', self._datos(),
                                           format='json').status_code, 202)
        for _ in range(3):
            self._esperar_envio()
            self.assertEqual(self.api.post('/api/activacion/reenviar/',
                                           {'codigo_cliente': '00040'},
                                           format='json').status_code, 202)
        self.assertEqual(len(mail.outbox), 6)

        # El séptimo se rechaza aunque cambie el contacto, y no se envía nada.
        self._esperar_envio()
        resp = self.api.post('/api/activacion/enviar/',
                             self._datos(email='otro@mail.com'), format='json')
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.data['code'], 'bloqueado')
        self.assertEqual(resp.data['error'], MSG_BLOQUEADO)
        self.assertEqual(len(mail.outbox), 6)

        # Tampoco se puede renovar el código con reenviar.
        self._esperar_envio()
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.data['code'], 'bloqueado')
        self.assertEqual(len(mail.outbox), 6)

    def test_la_ventana_de_envios_se_renueva_a_las_24h(self):
        solicitud = _crear_solicitud(ultimo_envio_at=timezone.now() - timedelta(minutes=2))
        SolicitudActivacion.objects.filter(pk=solicitud.pk).update(
            periodo_envio_at=timezone.now() - timedelta(hours=25), envios=MAX_ENVIOS)
        resp = self.api.post('/api/activacion/enviar/', self._datos(), format='json')
        self.assertEqual(resp.status_code, 202)
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.envios, 1)
        self.assertGreater(solicitud.periodo_envio_at, timezone.now() - timedelta(minutes=1))


class VerificarTests(PadronBase):
    def setUp(self):
        super().setUp()
        self.solicitud = _crear_solicitud()

    def test_codigo_mal_resta_intentos(self):
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '000000'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.intentos, 1)

    def test_codigo_ok(self):
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '123456'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['ok'])

    def test_bloqueo_por_intentos(self):
        for _ in range(5):
            self.api.post('/api/activacion/verificar/',
                          {'codigo_cliente': '00040', 'otp': '000000'}, format='json')
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '123456'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_expirado_rechazado(self):
        self.solicitud.expira_at = timezone.now() - timedelta(seconds=1)
        self.solicitud.save(update_fields=['expira_at'])
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '123456'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_sin_solicitud_409(self):
        SolicitudActivacion.objects.all().delete()
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '123456'}, format='json')
        self.assertEqual(resp.status_code, 409)

    def test_cuenta_activa_409(self):
        _crear_ficha(password='Clave12345')
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '123456'}, format='json')
        self.assertEqual(resp.status_code, 409)

    def test_consumida_409(self):
        self.solicitud.consumida_at = timezone.now()
        self.solicitud.save(update_fields=['consumida_at'])
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': '00040', 'otp': '123456'}, format='json')
        self.assertEqual(resp.status_code, 409)

    def test_validar_otp_relee_la_fila_bloqueada(self):
        # La instancia en memoria dice 0 intentos; la base ya tiene 5.
        self.solicitud.intentos = 5
        self.solicitud.save(update_fields=['intentos'])
        desactualizada = SolicitudActivacion(
            pk=self.solicitud.pk, numero_cliente='00040',
            codigo_hash=self.solicitud.codigo_hash, salt=self.solicitud.salt,
            expira_at=self.solicitud.expira_at, intentos=0)
        solicitud, error = _validar_otp(desactualizada, '123456')
        self.assertIsNone(solicitud)
        self.assertIn('intentos', error)


@override_settings(WHATSAPP_ENABLED=False, ACTIVACION_EMAIL_VIA_COLA=False)
class ReenviarTests(PadronBase):
    def setUp(self):
        super().setUp()
        self._padron(dni=12345678)
        self.solicitud = _crear_solicitud(
            ultimo_envio_at=timezone.now() - timedelta(minutes=2))

    def test_reenvia_a_los_contactos_guardados(self):
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 202)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('c@mail.com', mail.outbox[0].to)

    def test_cooldown_429(self):
        self.solicitud.ultimo_envio_at = timezone.now()
        self.solicitud.save(update_fields=['ultimo_envio_at'])
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 429)
        self.assertIn('reintentar_en', resp.data)

    def test_sin_solicitud_409(self):
        SolicitudActivacion.objects.all().delete()
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 409)

    def test_consumida_409(self):
        self.solicitud.consumida_at = timezone.now()
        self.solicitud.save(update_fields=['consumida_at'])
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 409)

    def test_cuenta_activa_409(self):
        _crear_ficha(password='Clave12345')
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 409)

    def test_codigo_vencido_pero_dentro_de_24h_reenvia(self):
        self.solicitud.expira_at = timezone.now() - timedelta(minutes=5)
        self.solicitud.ultimo_envio_at = timezone.now() - timedelta(minutes=30)
        self.solicitud.primer_envio_at = timezone.now() - timedelta(hours=2)
        self.solicitud.save()
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 202)

    def test_pasadas_24h_del_primer_envio_409(self):
        self.solicitud.ultimo_envio_at = timezone.now() - timedelta(minutes=30)
        self.solicitud.primer_envio_at = timezone.now() - timedelta(hours=25)
        self.solicitud.save()
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': '00040'}, format='json')
        self.assertEqual(resp.status_code, 409)


@override_settings(WHATSAPP_ENABLED=False, ACTIVACION_EMAIL_VIA_COLA=False)
class ConfirmarTests(PadronBase):
    def setUp(self):
        super().setUp()
        self._padron(nombre='Cliente Padrón', lista='4', loc='0001', pago='00',
                     regiva='C', percepcion='60', cuit='20-12345678-6',
                     domicilio='Calle 123', dni=12345678)
        self.localidad = Localidades.objects.create(codigo='0001', nombre='Posadas')
        self.pago = FormaPago.objects.create(
            id='00', nombre='Contado', lista='1', descuento=0, punitorio=0)
        self.solicitud = _crear_solicitud()

    def _confirmar(self, **kwargs):
        datos = {
            'codigo_cliente': '00040',
            'otp': '123456',
            'password1': 'Clave12345',
            'password2': 'Clave12345',
        }
        datos.update(kwargs)
        return self.api.post('/api/activacion/confirmar/', datos, format='json')

    def test_confirmar_ok_crea_cuenta_y_login(self):
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 200)
        self.assertIn('access', resp.data)
        self.assertIn('session_id', resp.data)
        cliente = Cliente.objects.get(numero_cliente='00040')
        self.assertEqual(cliente.nombre, 'Cliente Padrón')
        self.assertEqual(cliente.lista_precio, '4')
        self.assertEqual(cliente.codigo_localidad.codigo, '0001')
        self.assertEqual(cliente.condicion_pago_id, '00')
        self.assertEqual(cliente.tipo_responsable_iva, 'C')
        self.assertEqual(cliente.regimen_percepcion, '60')
        self.assertEqual(cliente.cuit, '20123456786')
        self.assertEqual(cliente.direccion, 'Calle 123')
        self.assertTrue(cliente.alta_automatica)
        self.assertTrue(cliente.whatsapp_verificado)
        self.assertEqual(cliente.user.email, 'c@mail.com')
        self.assertEqual(cliente.whatsapp, '5491112345678')
        self.assertTrue(cliente.user.has_usable_password())
        self.solicitud.refresh_from_db()
        self.assertIsNotNone(self.solicitud.consumida_at)
        # El JWT sirve para endpoints autenticados.
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        self.assertEqual(self.api.get('/api/permiso-descarga-lista/').status_code, 200)

    def test_confirmar_ficha_existente_conserva_datos_comerciales(self):
        _, ficha = _crear_ficha(numero='00040', username='cliente40',
                                lista='1', loc='9999', pago='99', tipo_iva='F')
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 200)
        ficha.refresh_from_db()
        self.assertEqual(ficha.lista_precio, '1')
        self.assertEqual(ficha.codigo_localidad.codigo, '9999')
        self.assertEqual(ficha.condicion_pago_id, '99')
        self.assertEqual(ficha.tipo_responsable_iva, 'F')
        self.assertTrue(ficha.user.has_usable_password())
        self.assertEqual(ficha.user.email, 'c@mail.com')
        self.assertEqual(ficha.whatsapp, '5491112345678')
        self.assertTrue(ficha.whatsapp_verificado)

    def test_confirmar_no_duplica_si_ya_existe_user_sin_password(self):
        user = User.objects.create(username='00040')
        user.set_unusable_password()
        user.save()
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(User.objects.filter(username='00040').count(), 1)
        self.assertEqual(Cliente.objects.filter(numero_cliente='00040').count(), 1)

    def test_confirmar_fallido_no_consume_ni_crea(self):
        resp = self._confirmar(otp='000000')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cliente.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertIsNone(self.solicitud.consumida_at)
        self.assertEqual(self._confirmar().status_code, 200)

    def test_confirmar_padron_caido_503(self):
        with override_settings(ERP_CLIENTES_DB_ALIAS='default'):
            resp = self._confirmar()
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data['code'], 'padron_no_disponible')
        self.assertFalse(User.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertIsNone(self.solicitud.consumida_at)

    def test_confirmar_inhabilitado_409(self):
        with self.connection_cursor() as cursor:
            cursor.execute("UPDATE clientes SET INHABILITA = '2024-05-01'")
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')
        self.assertFalse(User.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertIsNone(self.solicitud.consumida_at)

    def connection_cursor(self):
        from django.db import connections
        return connections['fasa'].cursor()

    def test_confirmar_dos_veces_segunda_409(self):
        self.assertEqual(self._confirmar().status_code, 200)
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_confirmar_username_solo_digitos_de_otro_numero_400(self):
        resp = self._confirmar(username='12345')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_confirmar_username_propio_numero_ok(self):
        resp = self._confirmar(username='00040')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['user']['username'], '00040')

    def test_confirmar_username_duplicado_400(self):
        User.objects.create_user(username='ocupado', password='x')
        resp = self._confirmar(username='ocupado')
        self.assertEqual(resp.status_code, 400)

    def test_confirmar_username_invalido_400(self):
        resp = self._confirmar(username='mal usuario!')
        self.assertEqual(resp.status_code, 400)

    def test_confirmar_ficha_con_usuario_numerico_lo_conserva(self):
        # Ficha 00040 sin contraseña cuyo usuario actual es '40'.
        _crear_ficha(numero='00040', username='40')
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['user']['username'], '40')

    def test_confirmar_ficha_con_usuario_numerico_propuesto_igual_ok(self):
        _crear_ficha(numero='00040', username='40')
        resp = self._confirmar(username='40')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['user']['username'], '40')

    def test_confirmar_ficha_con_usuario_numerico_otro_400(self):
        _crear_ficha(numero='00040', username='40')
        resp = self._confirmar(username='41')
        self.assertEqual(resp.status_code, 400)

    def test_confirmar_contrasenas_distintas_400(self):
        resp = self._confirmar(password2='OtraClave123')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cliente.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertIsNone(self.solicitud.consumida_at)

    def test_confirmar_clave_debil_400(self):
        resp = self._confirmar(password1='123', password2='123')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cliente.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertIsNone(self.solicitud.consumida_at)

    def test_confirmar_faltan_defaults_409(self):
        borrar_padron()
        self._padron(nombre='Cliente Padrón', loc='ZZZZ', pago='YY')
        Localidades.objects.all().delete()
        FormaPago.objects.all().delete()
        with override_settings(ACTIVACION_DEFAULT_LOCALIDAD='XXXX',
                               ACTIVACION_DEFAULT_CONDICION_PAGO='WW'):
            resp = self._confirmar()
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'requiere_ventas')
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cliente.objects.exists())

    def test_confirmar_codigo_vencido_entre_verificar_y_confirmar(self):
        self.assertEqual(self.api.post('/api/activacion/verificar/',
                                       {'codigo_cliente': '00040', 'otp': '123456'},
                                       format='json').status_code, 200)
        self.solicitud.expira_at = timezone.now() - timedelta(seconds=1)
        self.solicitud.save(update_fields=['expira_at'])
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.exists())
        self.solicitud.refresh_from_db()
        self.assertIsNone(self.solicitud.consumida_at)

    def test_confirmar_user_huerfano_con_password_409(self):
        User.objects.create_user(username='00040', password='x')
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'ya_activa')

    def test_confirmar_lista_invalida_usa_default(self):
        with self.connection_cursor() as cursor:
            cursor.execute("UPDATE clientes SET LISTA = '9', REGIVA = 'X'")
        resp = self._confirmar()
        self.assertEqual(resp.status_code, 200)
        cliente = Cliente.objects.get(numero_cliente='00040')
        self.assertEqual(cliente.lista_precio, '1')
        self.assertEqual(cliente.tipo_responsable_iva, 'F')

    def test_confirmar_con_username_nuevo(self):
        resp = self._confirmar(username='walterv')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['user']['username'], 'walterv')
        login = self.api.post('/api/token/', {'username': '40', 'password': 'Clave12345'},
                              format='json')
        self.assertEqual(login.status_code, 200)

    def test_confirmar_envia_bienvenida_email_y_whatsapp(self):
        with mock.patch.object(VogelWhatsAppClient, 'send_text',
                               return_value={'sent': True, 'message_id': 'w1'}) as mock_wa:
            resp = self._confirmar()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('c@mail.com', mail.outbox[0].to)
        self.assertIn('Bienvenid', mail.outbox[0].subject)
        mock_wa.assert_called_once()
        args, _ = mock_wa.call_args
        self.assertEqual(args[0], '5491112345678')

    def test_confirmar_bienvenida_no_bloquea_si_falla(self):
        with mock.patch.object(VogelWhatsAppClient, 'send_text',
                               side_effect=RuntimeError('wa caído')), \
                mock.patch('api.activacion_views.send_mail',
                           side_effect=RuntimeError('smtp caído')):
            resp = self._confirmar()
        self.assertEqual(resp.status_code, 200)
        self.assertIn('access', resp.data)


@override_settings(WHATSAPP_ENABLED=False, ACTIVACION_EMAIL_VIA_COLA=False)
class JsonTiposTests(PadronBase):
    """Los campos JSON pueden venir como número o texto; nunca rompen con 500."""

    def setUp(self):
        super().setUp()
        self._padron(dni=12345678)
        self.solicitud = _crear_solicitud(
            ultimo_envio_at=timezone.now() - timedelta(minutes=2))

    def test_numeros_se_aceptan_como_texto(self):
        resp = self.api.post('/api/activacion/iniciar/',
                             {'codigo_cliente': 40, 'documento': 12345678},
                             format='json')
        self.assertEqual(resp.status_code, 200)
        resp = self.api.post('/api/activacion/verificar/',
                             {'codigo_cliente': 40, 'otp': 123456}, format='json')
        self.assertEqual(resp.status_code, 200)
        resp = self.api.post('/api/activacion/reenviar/',
                             {'codigo_cliente': 40}, format='json')
        self.assertEqual(resp.status_code, 202)

    def test_listas_objetos_y_booleanos_400_en_todos_los_campos(self):
        casos = {
            'iniciar': {'codigo_cliente': '40', 'documento': '12345678'},
            'enviar': {'codigo_cliente': '40', 'documento': '12345678',
                       'email': 'c@mail.com', 'whatsapp': '11-1234-5678'},
            'reenviar': {'codigo_cliente': '40'},
            'verificar': {'codigo_cliente': '40', 'otp': '123456'},
            'confirmar': {'codigo_cliente': '40', 'otp': '123456',
                          'password1': 'Clave12345', 'password2': 'Clave12345'},
        }
        for endpoint, base in casos.items():
            for campo in base:
                for malo in ([1], {'x': 1}, True):
                    datos = dict(base, **{campo: malo})
                    resp = self.api.post(f'/api/activacion/{endpoint}/', datos,
                                         format='json')
                    self.assertEqual(resp.status_code, 400,
                                     (endpoint, campo, malo))

    def test_cuerpo_json_que_no_es_objeto_400(self):
        for endpoint in ('iniciar', 'enviar', 'reenviar', 'verificar', 'confirmar'):
            resp = self.api.post(f'/api/activacion/{endpoint}/', [1, 2], format='json')
            self.assertEqual(resp.status_code, 400, endpoint)


class LoginDualTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.api = APIClient()
        _, self.cliente = _crear_ficha(username='cliente40', password='Clave12345')

    def test_login_con_numero_cliente(self):
        resp = self.api.post('/api/token/', {'username': '40', 'password': 'Clave12345'},
                             format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('session_id', resp.data)

    def test_login_con_username_sigue_igual(self):
        resp = self.api.post('/api/token/', {'username': 'cliente40', 'password': 'Clave12345'},
                             format='json')
        self.assertEqual(resp.status_code, 200)

    def test_login_sin_password_409(self):
        user = User.objects.create(username='sinclave')
        user.set_unusable_password()
        user.save()
        loc = Localidades.objects.get(codigo='9999')
        pago = FormaPago.objects.get(id='99')
        Cliente.objects.create(user=user, numero_cliente='00042', nombre='Sin Clave',
                               lista_precio='1', codigo_localidad=loc, condicion_pago=pago,
                               tipo_responsable_iva='C')
        resp = self.api.post('/api/token/', {'username': '00042', 'password': 'x'},
                             format='json')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'activacion_pendiente')


@override_settings(WHATSAPP_ENABLED=False)
class VogelClientTests(TestCase):
    def test_normalize_phone_ar(self):
        self.assertEqual(normalize_phone_ar('11-1234-5678'), '5491112345678')
        self.assertEqual(normalize_phone_ar('03764-123456'), '5493764123456')
        self.assertEqual(normalize_phone_ar('+54 9 376 412-3456'), '5493764123456')
        self.assertIsNone(normalize_phone_ar('abc'))
        self.assertIsNone(normalize_phone_ar('123'))

    def test_deshabilitado_no_hace_red(self):
        resultado = VogelWhatsAppClient().send_text('5491112345678', 'hola', external_ref='test')
        self.assertEqual(resultado, {'sent': False, 'reason': 'not_configured'})


class ColaEmailTests(PadronBase):
    def _sin_fe(self):
        dbs = dict(settings.DATABASES)
        dbs.pop('fe', None)
        return dbs

    def test_sanitizar_latin1(self):
        from api.services.email_cola import sanitizar_latin1
        self.assertEqual(sanitizar_latin1('código verificación'), 'código verificación')
        self.assertNotIn('😀', sanitizar_latin1('hola 😀'))
        self.assertIsNone(sanitizar_latin1(None))

    def test_sin_alias_fe_devuelve_none(self):
        from api.services.email_cola import encolar_email
        with self.settings(DATABASES=self._sin_fe()):
            self.assertIsNone(encolar_email('a@b.com', 'asunto', cuerpo_texto='hola'))

    def test_destinatario_invalido_devuelve_none(self):
        from api.services.email_cola import encolar_email
        with self.settings(DATABASES=self._sin_fe()):
            self.assertIsNone(encolar_email('a@b.com,otro@c.com', 'asunto'))
            self.assertIsNone(encolar_email('áé@b.com', 'asunto'))

    def test_enviar_cae_a_smtp_si_no_hay_cola(self):
        # Sin alias `fe`, el envío cae al SMTP directo (locmem en CI).
        self._padron(numero='00043', dni=12345678)
        with self.settings(DATABASES=self._sin_fe(),
                           ACTIVACION_EMAIL_VIA_COLA=True,
                           WHATSAPP_ENABLED=False):
            _crear_ficha(numero='00043', username='cliente43')
            api = APIClient()
            resp = api.post('/api/activacion/enviar/', {
                'codigo_cliente': '00043', 'documento': '12345678',
                'email': 'c@mail.com', 'whatsapp': '11-1234-5678'}, format='json')
            self.assertEqual(resp.status_code, 202)
            self.assertEqual(resp.data['canales']['email'], 'ok')
            self.assertEqual(len(mail.outbox), 1)
            self.assertIn('c@mail.com', mail.outbox[0].to)


class StaffFichaTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.api = APIClient()
        self.admin = User.objects.create_user(username='admin', password='x', is_staff=True)
        _, self.cliente = _crear_ficha(numero='00044', username='cliente44')
        self.api.force_authenticate(self.admin)

    def test_get_single_trae_whatsapp(self):
        resp = self.api.get(f'/api/staff/clientes/{self.cliente.pk}/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('whatsapp', resp.data)
        self.assertIn('whatsapp_verificado', resp.data)
        self.assertIn('alta_automatica', resp.data)

    def test_put_actualiza_whatsapp_y_username(self):
        resp = self.api.put(f'/api/staff/clientes/{self.cliente.pk}/', {
            'whatsapp': '11-1234-5678', 'username': 'walter44'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.whatsapp, '5491112345678')
        self.assertEqual(self.cliente.user.username, 'walter44')

    def test_put_whatsapp_invalido_400(self):
        resp = self.api.put(f'/api/staff/clientes/{self.cliente.pk}/',
                            {'whatsapp': 'no-es-numero'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_put_username_duplicado_400(self):
        User.objects.create_user(username='ocupado2', password='x')
        resp = self.api.put(f'/api/staff/clientes/{self.cliente.pk}/',
                            {'username': 'ocupado2'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_put_cambiar_whatsapp_desverifica(self):
        self.cliente.whatsapp = '5491112345678'
        self.cliente.whatsapp_verificado = True
        self.cliente.save(update_fields=['whatsapp', 'whatsapp_verificado'])
        resp = self.api.put(f'/api/staff/clientes/{self.cliente.pk}/',
                            {'whatsapp': '11-9999-8888'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.whatsapp_verificado)

    def test_get_single_trae_is_staff(self):
        resp = self.api.get(f'/api/staff/clientes/{self.cliente.pk}/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('is_staff', resp.data)
        self.assertFalse(resp.data['is_staff'])

    def test_put_marca_staff(self):
        self.assertFalse(self.cliente.user.is_staff)
        resp = self.api.put(f'/api/staff/clientes/{self.cliente.pk}/',
                            {'is_staff': True}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.cliente.refresh_from_db()
        self.assertTrue(self.cliente.user.is_staff)

    def test_put_quita_staff(self):
        self.cliente.user.is_staff = True
        self.cliente.user.save(update_fields=['is_staff'])
        resp = self.api.put(f'/api/staff/clientes/{self.cliente.pk}/',
                            {'is_staff': False}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.user.is_staff)

    def test_put_is_staff_no_bool_400(self):
        resp = self.api.put(f'/api/staff/clientes/{self.cliente.pk}/',
                            {'is_staff': 'si'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_put_no_permite_quitarse_staff_propio(self):
        loc = Localidades.objects.get(codigo='9999')
        pago = FormaPago.objects.get(id='99')
        propio = Cliente.objects.create(
            user=self.admin, numero_cliente='00045', nombre='Admin',
            lista_precio='1', codigo_localidad=loc, condicion_pago=pago,
            tipo_responsable_iva='C')
        resp = self.api.put(f'/api/staff/clientes/{propio.pk}/',
                            {'is_staff': False}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_staff)
