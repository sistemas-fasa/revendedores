"""Activación de cuenta contra el padrón del ERP, verificada con CUIT o DNI.

Flujo:
1. POST /api/activacion/iniciar/   {codigo_cliente, documento} -> nombre.
2. POST /api/activacion/enviar/    {codigo_cliente, documento, email, whatsapp}
   -> guarda contactos en la solicitud y envía OTP.
3. POST /api/activacion/reenviar/   {codigo_cliente} -> reenvía a los contactos
   guardados (cooldown 60s, ventana de 24 h).
4. POST /api/activacion/verificar/  {codigo_cliente, otp} -> valida sin consumir.
5. POST /api/activacion/confirmar/  {codigo_cliente, otp, username, password1, password2}
   -> valida todo, crea/completa User + Cliente y devuelve JWT (login automático).

Ninguna cuenta se crea antes de confirmar. El código y el documento nunca se
guardan ni se registran en texto plano.

Ver docs/specs/activacion-cuenta-otp.md.
"""

import hashlib
import logging
import re
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import IntegrityError, OperationalError, transaction
from django.template.loader import render_to_string
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken

from .erp_clientes import (
    PadronNoDisponible,
    _cuit_compartido,
    buscar_en_padron,
    documento_coincide,
    normalizar_codigo,
    tiene_documento,
)
from .services.vogel_whatsapp import VogelWhatsAppClient, normalize_phone_ar

logger = logging.getLogger('api')

MAX_INTENTOS_DOCUMENTO = 5
BLOQUEO_DOCUMENTO = timedelta(hours=1)
VENTANA_REENVIO = timedelta(hours=24)
MAX_ENVIOS = 6

MSG_YA_ACTIVA = 'Esta cuenta ya tiene contraseña. Ingresá o usá "¿Olvidaste tu contraseña?".'
MSG_REQUIERE_VENTAS = 'No podemos activar tu cuenta desde acá. Comunicate con Ventas.'
MSG_PADRON = 'No pudimos validar tus datos. Intentá en unos minutos.'
MSG_DOCUMENTO = ('El CUIT o DNI no coincide con el que tenemos registrado. '
                 'Revisalo o comunicate con Ventas.')
MSG_SIN_PENDIENTE = 'No hay activación pendiente para este código.'
MSG_BLOQUEADO = 'Demasiados intentos. Probá más tarde o comunicate con Ventas.'


class ActivacionRateThrottle(AnonRateThrottle):
    """Limita los pedidos de activación para evitar abuso/spam de OTP.

    Scope propio (`activacion`): la cuota no se comparte con el recupero
    por link ni con otros throttles anónimos.
    """

    scope = 'activacion'
    rate = '10/hour'


class _Espera(Exception):
    """Cooldown de reenvío vigente."""

    def __init__(self, segundos):
        self.segundos = segundos
        super().__init__(str(segundos))


class _SinPendiente(Exception):
    """La solicitud ya se consumió y no corresponde reabrirla."""


class _LimiteEnvios(Exception):
    """Se agotaron los códigos permitidos en la ventana de 24 horas."""


class _ErrorConfirmacion(Exception):
    """Error dentro de la transacción de confirmación (hace rollback)."""

    def __init__(self, status_code, mensaje, code=None):
        self.status_code = status_code
        self.mensaje = mensaje
        self.code = code
        super().__init__(mensaje)

    def response(self):
        return _error(self.mensaje, self.status_code, self.code)


def _error(mensaje, codigo_http, code=None, **extra):
    payload = {'error': mensaje}
    if code:
        payload['code'] = code
    payload.update(extra)
    return Response(payload, status=codigo_http)


def _leer_campos(data, *nombres):
    """Devuelve el texto de cada campo, o None si algún valor no es escalar.

    Acepta texto y números (JSON). Listas, objetos y booleanos son inválidos:
    un documento o un código nunca pueden ser un booleano ni una estructura.
    """
    if not hasattr(data, 'get'):
        return None
    valores = {}
    for nombre in nombres:
        valor = data.get(nombre)
        if valor is None:
            valores[nombre] = ''
        elif isinstance(valor, bool) or not isinstance(valor, (str, int, float)):
            return None
        else:
            valores[nombre] = str(valor)
    return valores


def _error_codigo():
    return _error(
        'Ingresá tu código de cliente (solo números, como figura en la factura).',
        status.HTTP_400_BAD_REQUEST)


def _error_ya_activa():
    return _error(MSG_YA_ACTIVA, status.HTTP_409_CONFLICT, 'ya_activa')


def _error_requiere_ventas():
    return _error(MSG_REQUIERE_VENTAS, status.HTTP_409_CONFLICT, 'requiere_ventas')


def _error_padron():
    return _error(MSG_PADRON, status.HTTP_503_SERVICE_UNAVAILABLE, 'padron_no_disponible')


def _error_sin_pendiente():
    return _error(MSG_SIN_PENDIENTE, status.HTTP_409_CONFLICT)


def _codigo_valido(codigo):
    """Número de 5 dígitos normalizado, o None."""
    numero = normalizar_codigo(codigo)
    if numero is None or len(numero) != 5:
        return None
    return numero


def _cliente_local(numero):
    from .models import Cliente
    return Cliente.objects.select_related('user').filter(numero_cliente=numero).first()


def _solicitud(numero):
    from .models import SolicitudActivacion
    return SolicitudActivacion.objects.filter(numero_cliente=numero).first()


def _bloqueada(solicitud):
    return bool(solicitud and solicitud.bloqueada_hasta
                and solicitud.bloqueada_hasta > timezone.now())


def _error_bloqueado(solicitud):
    segundos = max(1, int((solicitud.bloqueada_hasta - timezone.now()).total_seconds()))
    return _error(MSG_BLOQUEADO, status.HTTP_429_TOO_MANY_REQUESTS,
                  'bloqueado', reintentar_en=segundos)


def _enmascarar_email(email):
    """Muestra una versión parcial del email (j***@gmail.com) para confirmar destino."""
    try:
        local, dominio = email.split('@')
    except ValueError:
        return '***'
    if len(local) <= 2:
        visible = local[:1] + '***'
    else:
        visible = local[:1] + '***' + local[-1:]
    return f'{visible}@{dominio}'


def _enmascarar_whatsapp(phone):
    if not phone or len(phone) < 5:
        return '***'
    return f'{phone[:3]}***{phone[-2:]}'


def _otp_settings():
    return {
        'longitud': getattr(settings, 'ACTIVACION_OTP_LONGITUD', 6),
        'expira_seg': getattr(settings, 'ACTIVACION_OTP_EXPIRA_SEG', 600),
        'max_intentos': getattr(settings, 'ACTIVACION_OTP_MAX_INTENTOS', 5),
        'cooldown_seg': getattr(settings, 'ACTIVACION_OTP_REENVIO_COOLDOWN_SEG', 60),
    }


def _generar_otp(longitud):
    return str(secrets.randbelow(10 ** longitud)).zfill(longitud)


def _hash_otp(otp, salt):
    return hashlib.sha256(f'{salt}{otp}'.encode('utf-8')).hexdigest()


def _texto_whatsapp(otp, expira_min):
    return (
        'Ferretería Avenida - Portal de Ventas. '
        f'Tu código de verificación es {otp}. '
        f'Vence en {expira_min} minutos. No lo compartas con nadie.'
    )


def _texto_bienvenida_whatsapp(cliente, portal_url):
    return (
        'Ferretería Avenida - Portal de Ventas. '
        f'Hola {cliente.nombre}, tu cuenta quedó activada. '
        f'Entrá con tu código {cliente.numero_cliente} o tu usuario '
        f'"{cliente.user.username}": {portal_url}'
    )


def _enviar_bienvenida(cliente):
    """Bienvenida post-activación por email + WhatsApp. Best-effort: nunca levanta."""
    try:
        email = (cliente.user.email or '').strip()
        whatsapp = (cliente.whatsapp or '').strip()
        if not email and not whatsapp:
            return {'email': 'omitido', 'whatsapp': 'omitido'}
        portal_url = getattr(settings, 'FRONTEND_URL', '').rstrip('/') or 'https://ventas.ferreteriaavenida.com.ar'
        contexto = {
            'nombre': cliente.nombre,
            'numero_cliente': cliente.numero_cliente,
            'username': cliente.user.username,
            'portal_url': portal_url,
        }
        resultado = {'email': 'omitido', 'whatsapp': 'omitido'}
        if email:
            asunto = '[FASA] Bienvenido al Portal de Ventas'
            try:
                html = render_to_string('emails/bienvenida.html', contexto)
            except Exception:
                logger.exception('No se pudo renderizar el template de bienvenida')
                html = None
            texto = (
                f"Hola {cliente.nombre},\n\nTu cuenta del Portal de Ventas "
                f"quedó activada.\nEntrá con tu código {cliente.numero_cliente} "
                f"o tu usuario \"{cliente.user.username}\": {portal_url}\n\n"
                'Ferretería Avenida - Portal de Ventas'
            )
            enviado = False
            if getattr(settings, 'ACTIVACION_EMAIL_VIA_COLA', True):
                try:
                    from .services.email_cola import encolar_email
                    enviado = encolar_email(email, asunto, cuerpo_html=html,
                                            cuerpo_texto=texto) is not None
                except Exception:
                    logger.exception('No se pudo encolar la bienvenida, caigo a SMTP directo')
                    enviado = False
            if not enviado:
                try:
                    send_mail(asunto, texto, settings.DEFAULT_FROM_EMAIL, [email],
                              html_message=html, fail_silently=False)
                    enviado = True
                except Exception:
                    logger.exception('Error enviando bienvenida por email a %s', email)
            resultado['email'] = 'ok' if enviado else 'error'
        if whatsapp:
            try:
                envio = VogelWhatsAppClient().send_text(
                    whatsapp,
                    _texto_bienvenida_whatsapp(cliente, portal_url),
                    external_ref=f"bienvenida:{cliente.numero_cliente}:{uuid.uuid4().hex[:8]}",
                )
                if envio.get('sent'):
                    resultado['whatsapp'] = 'ok'
                elif envio.get('reason') == 'not_configured':
                    resultado['whatsapp'] = 'omitido'
                else:
                    resultado['whatsapp'] = 'error'
            except Exception:
                logger.exception('Error enviando bienvenida por WhatsApp a %s',
                                 _enmascarar_whatsapp(whatsapp))
                resultado['whatsapp'] = 'error'
        return resultado
    except Exception:
        logger.exception('Error inesperado enviando bienvenida al cliente %s',
                         getattr(cliente, 'numero_cliente', '?'))
        return {'email': 'error', 'whatsapp': 'error'}


def _motivo_requiere_ventas(numero, datos):
    """Motivo (para el log) por el que no se puede activar, o None."""
    if not datos.get('habilitado'):
        return 'inhabilitado'
    if not tiene_documento(datos):
        return 'sin_documento'
    User = get_user_model()
    cliente = _cliente_local(numero)
    usuario = cliente.user if cliente is not None else User.objects.filter(username=numero).first()
    if usuario is not None:
        if not usuario.is_active:
            return 'usuario_inactivo'
        if usuario.is_staff or usuario.is_superuser:
            return 'usuario_staff'
        if cliente is None and usuario.has_usable_password():
            return 'usuario_sin_ficha'
    return None


def _cuits_compartidos(*valores):
    """CUITs (solo dígitos) de los valores dados que el padrón repite en exceso."""
    compartidos = set()
    for valor in valores:
        digitos = re.sub(r'\D', '', str(valor or ''))
        if len(digitos) == 11 and digitos not in compartidos and _cuit_compartido(digitos):
            compartidos.add(digitos)
    return compartidos


def _validar_documento(numero, solicitud, documento, datos):
    """Bloqueo, comparación y contador de documento, con la fila bloqueada.

    Nunca decide con una instancia desactualizada: vuelve a leer la solicitud
    con `select_for_update` y persiste el intento aunque la respuesta sea error.
    Devuelve una respuesta de error o None.
    """
    from .models import SolicitudActivacion
    with transaction.atomic():
        if solicitud is None or solicitud.pk is None:
            solicitud, _ = SolicitudActivacion.objects.get_or_create(numero_cliente=numero)
        registro = (SolicitudActivacion.objects.select_for_update()
                    .filter(pk=solicitud.pk).first())
        if registro is None:
            return _error_sin_pendiente()
        if _bloqueada(registro):
            return _error_bloqueado(registro)
        if not (documento or '').strip():
            return _error('Ingresá tu CUIT o DNI.', status.HTTP_400_BAD_REQUEST)
        compartidos = _cuits_compartidos(documento, datos.get('cuit'))
        if not documento_coincide(documento, datos, compartidos):
            registro.intentos_documento += 1
            campos = ['intentos_documento', 'actualizada_at']
            if registro.intentos_documento >= MAX_INTENTOS_DOCUMENTO:
                registro.intentos_documento = 0
                registro.bloqueada_hasta = timezone.now() + BLOQUEO_DOCUMENTO
                campos.append('bloqueada_hasta')
            registro.save(update_fields=campos)
            return _error(MSG_DOCUMENTO, status.HTTP_400_BAD_REQUEST,
                          'documento_no_coincide')
        if registro.intentos_documento:
            registro.intentos_documento = 0
            registro.save(update_fields=['intentos_documento', 'actualizada_at'])
        return None


def _validar_comun(numero, documento):
    """Validaciones compartidas por iniciar y enviar.

    Devuelve (datos_del_padron, respuesta_de_error). datos es None si hay error.
    """
    cliente = _cliente_local(numero)
    if cliente is not None and cliente.user.has_usable_password():
        return None, _error_ya_activa()
    try:
        datos = buscar_en_padron(numero)
    except PadronNoDisponible:
        logger.warning('Activación %s: padrón no disponible', numero)
        return None, _error_padron()
    if datos is None:
        logger.info('Activación %s: código inexistente en el padrón', numero)
        return None, _error(
            'No encontramos ese código de cliente. Verificá el número o comunicate con Ventas.',
            status.HTTP_404_NOT_FOUND)
    try:
        motivo = _motivo_requiere_ventas(numero, datos)
    except PadronNoDisponible:
        logger.warning('Activación %s: padrón no disponible al leer documentos', numero)
        return None, _error_padron()
    if motivo:
        logger.info('Activación %s: requiere ventas (%s)', numero, motivo)
        return None, _error_requiere_ventas()
    solicitud = _solicitud(numero)
    try:
        error = _validar_documento(numero, solicitud, documento, datos)
    except PadronNoDisponible:
        logger.warning('Activación %s: padrón no disponible al contar CUIT', numero)
        return None, _error_padron()
    if error is not None:
        return None, error
    return datos, None


def _nuevo_codigo(solicitud, ahora, cfg):
    """Genera y guarda (hasheado) un código nuevo. Devuelve el OTP en claro."""
    otp = _generar_otp(cfg['longitud'])
    solicitud.salt = secrets.token_hex(16)
    solicitud.codigo_hash = _hash_otp(otp, solicitud.salt)
    solicitud.expira_at = ahora + timedelta(seconds=cfg['expira_seg'])
    solicitud.ultimo_envio_at = ahora
    solicitud.intentos = 0
    solicitud.canal_email_estado = 'PENDIENTE'
    solicitud.canal_whatsapp_estado = 'PENDIENTE'
    solicitud.whatsapp_message_id = ''
    return otp


def _preparar_envio(numero, email, whatsapp, reabrir_consumida=False):
    """Guarda contactos y genera un código nuevo con lock. Devuelve (solicitud, otp).

    Limita a MAX_ENVIOS códigos por número cada 24 horas, sumando enviar y
    reenviar y aunque cambie el contacto. La ventana arranca en el primer envío
    del período (`periodo_envio_at`), no en `primer_envio_at` (que cambia con el
    contacto). Una solicitud consumida solo se reabre desde `enviar`.
    """
    from .models import SolicitudActivacion
    cfg = _otp_settings()
    ahora = timezone.now()
    with transaction.atomic():
        SolicitudActivacion.objects.get_or_create(numero_cliente=numero)
        solicitud = SolicitudActivacion.objects.select_for_update().get(numero_cliente=numero)
        if solicitud.consumida_at is not None:
            if not reabrir_consumida:
                raise _SinPendiente()
            # La cuenta se borró o quedó sin contraseña: empieza un período nuevo.
            solicitud.consumida_at = None
            solicitud.primer_envio_at = ahora
            solicitud.periodo_envio_at = ahora
            solicitud.envios = 0
        if (solicitud.periodo_envio_at is None
                or ahora - solicitud.periodo_envio_at >= VENTANA_REENVIO):
            solicitud.periodo_envio_at = ahora
            solicitud.envios = 0
        if solicitud.envios >= MAX_ENVIOS:
            raise _LimiteEnvios()
        if solicitud.ultimo_envio_at:
            espera = cfg['cooldown_seg'] - (ahora - solicitud.ultimo_envio_at).total_seconds()
            if espera > 0:
                raise _Espera(max(1, int(espera)))
        # La ventana de 24 h por contacto corre desde el primer envío al contacto actual.
        if (solicitud.email != email or solicitud.whatsapp != whatsapp
                or solicitud.primer_envio_at is None):
            solicitud.primer_envio_at = ahora
        solicitud.email = email
        solicitud.whatsapp = whatsapp
        solicitud.envios += 1
        otp = _nuevo_codigo(solicitud, ahora, cfg)
        solicitud.save()
    return solicitud, otp


def _enviar_codigo(solicitud, nombre, otp):
    """Manda el OTP por email y WhatsApp y guarda el estado de cada canal."""
    cfg = _otp_settings()
    expira_min = max(1, cfg['expira_seg'] // 60)
    email = (solicitud.email or '').strip()
    whatsapp = (solicitud.whatsapp or '').strip()
    resultado = {'email': 'error', 'whatsapp': 'omitido', 'whatsapp_message_id': ''}
    nombre = nombre or 'cliente'

    try:
        html = render_to_string('emails/activacion_otp.html', {
            'otp': otp,
            'expira_min': expira_min,
            'nombre': nombre,
        })
    except Exception:
        logger.exception('No se pudo renderizar el template de activación')
        html = None
    texto = (
        f'Hola {nombre},\n\nTu código de verificación es {otp}. '
        f'Vence en {expira_min} minutos. No lo compartas con nadie.\n\n'
        'Ferretería Avenida - Portal de Ventas'
    )
    asunto = '[FASA] Tu código de activación del Portal de Ventas'
    email_ok = False
    if getattr(settings, 'ACTIVACION_EMAIL_VIA_COLA', True):
        try:
            from .services.email_cola import encolar_email
            email_ok = encolar_email(email, asunto, cuerpo_html=html, cuerpo_texto=texto) is not None
            if not email_ok:
                logger.warning('Cola de emails no disponible, caigo a SMTP directo')
        except Exception:
            logger.exception('No se pudo encolar el OTP, caigo a SMTP directo')
            email_ok = False
    if not email_ok:
        try:
            send_mail(asunto, texto, settings.DEFAULT_FROM_EMAIL, [email],
                      html_message=html, fail_silently=False)
            email_ok = True
        except Exception:
            logger.exception('Error enviando OTP por email a %s', email)
    if email_ok:
        resultado['email'] = 'ok'

    envio = VogelWhatsAppClient().send_text(
        whatsapp,
        _texto_whatsapp(otp, expira_min),
        external_ref=f"activacion:{solicitud.numero_cliente}:{uuid.uuid4().hex[:8]}",
    )
    if envio.get('sent'):
        resultado['whatsapp'] = 'ok'
        resultado['whatsapp_message_id'] = envio.get('message_id') or ''
    elif envio.get('reason') == 'not_configured':
        resultado['whatsapp'] = 'omitido'
    else:
        resultado['whatsapp'] = 'error'
        logger.warning('OTP WhatsApp no enviado a %s: %s',
                       _enmascarar_whatsapp(whatsapp), envio.get('reason'))

    solicitud.canal_email_estado = 'ENVIADO' if resultado['email'] == 'ok' else 'ERROR'
    solicitud.canal_whatsapp_estado = (
        'ENVIADO' if resultado['whatsapp'] == 'ok'
        else ('PENDIENTE' if resultado['whatsapp'] == 'omitido' else 'ERROR')
    )
    solicitud.whatsapp_message_id = resultado['whatsapp_message_id']
    solicitud.save(update_fields=[
        'canal_email_estado', 'canal_whatsapp_estado', 'whatsapp_message_id', 'actualizada_at'])
    return resultado


def _validar_otp(solicitud, otp):
    """Devuelve (solicitud, error). Suma el intento ante código incorrecto.

    Bloquea la fila y recién ahí revisa vencimiento, intentos y código: dos
    pedidos simultáneos no pueden saltearse el máximo. El intento se persiste
    aunque la respuesta sea un error.
    """
    from .models import SolicitudActivacion
    cfg = _otp_settings()
    with transaction.atomic():
        registro = (SolicitudActivacion.objects.select_for_update()
                    .filter(pk=solicitud.pk).first())
        if registro is None or not registro.codigo_hash or registro.expira_at is None:
            return None, 'No hay un código vigente. Pedí uno nuevo.'
        if registro.expira_at <= timezone.now():
            return None, 'El código venció. Pedí uno nuevo.'
        if registro.intentos >= cfg['max_intentos']:
            return None, 'Superaste los intentos. Pedí un código nuevo.'
        if not secrets.compare_digest(
                registro.codigo_hash, _hash_otp((otp or '').strip(), registro.salt)):
            registro.intentos += 1
            campos = ['intentos', 'actualizada_at']
            if registro.intentos >= cfg['max_intentos']:
                registro.expira_at = timezone.now()
                campos.append('expira_at')
            registro.save(update_fields=campos)
            restantes = max(0, cfg['max_intentos'] - registro.intentos)
            return None, f'Código incorrecto. Te quedan {restantes} intentos.'
    return registro, None


def _datos_ficha(datos):
    """Datos comerciales del padrón listos para crear la ficha local."""
    from .models import Cliente, FormaPago, Localidades

    lista = datos.get('lista') or ''
    if lista not in ('1', '4'):
        lista = getattr(settings, 'ACTIVACION_DEFAULT_LISTA_PRECIO', '1')
    if lista not in ('1', '4'):
        lista = '1'

    default_localidad = getattr(settings, 'ACTIVACION_DEFAULT_LOCALIDAD', '0001')
    loc_codigo = datos.get('localidad') or default_localidad
    localidad = Localidades.objects.filter(codigo=loc_codigo).first()
    if localidad is None:
        localidad = Localidades.objects.filter(codigo=default_localidad).first()

    default_pago = getattr(settings, 'ACTIVACION_DEFAULT_CONDICION_PAGO', '00')
    pago_id = datos.get('pago') or default_pago
    condicion = FormaPago.objects.filter(id=pago_id).first()
    if condicion is None:
        condicion = FormaPago.objects.filter(id=default_pago).first()

    tipos_iva = {codigo for codigo, _ in Cliente.TIPO_RESPONSABILIDAD_IVA}
    tipo_iva = datos.get('regiva') or ''
    if tipo_iva not in tipos_iva:
        tipo_iva = getattr(settings, 'ACTIVACION_DEFAULT_TIPO_IVA', 'F')
    if tipo_iva not in tipos_iva:
        tipo_iva = 'F'

    percepcion = datos.get('percepcion') or ''
    percepcion = '60' if percepcion == '60' else ''

    cuit = re.sub(r'\D', '', datos.get('cuit') or '')

    return {
        'nombre': (datos.get('nombre') or '')[:100],
        'lista': lista,
        'localidad': localidad,
        'condicion': condicion,
        'tipo_iva': tipo_iva,
        'percepcion': percepcion,
        'cuit': cuit if len(cuit) == 11 else '',
        'direccion': (datos.get('domicilio') or '')[:200],
    }


def _validar_username(nuevo, numero, usuario_actual):
    """Devuelve (username_final, mensaje_de_error)."""
    User = get_user_model()
    propuesto = (nuevo or '').strip()
    if propuesto:
        try:
            UnicodeUsernameValidator()(propuesto)
        except ValidationError:
            return None, ('El nombre de usuario solo puede tener letras, números y @/./+/-/_.')
        final = propuesto
    elif usuario_actual is not None:
        final = usuario_actual.username
    else:
        final = numero
    # Un usuario solo de dígitos se confundiría con el número de otro cliente,
    # salvo el número propio o el usuario que la ficha ya tiene (ej: '40').
    ya_lo_tiene = usuario_actual is not None and final == usuario_actual.username
    if not ya_lo_tiene and final.isdigit() and final != numero:
        return None, 'El nombre de usuario no puede ser solo números. Elegí otro.'
    ocupado = User.objects.filter(username=final)
    if usuario_actual is not None:
        ocupado = ocupado.exclude(pk=usuario_actual.pk)
    if ocupado.exists():
        return None, 'Ese nombre de usuario ya está en uso. Elegí otro.'
    return final, None


def _nombre_conocido(numero):
    cliente = _cliente_local(numero)
    if cliente is not None:
        return cliente.nombre
    try:
        datos = buscar_en_padron(numero)
    except PadronNoDisponible:
        return ''
    return (datos or {}).get('nombre') or ''


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([ActivacionRateThrottle])
def iniciar(request):
    campos = _leer_campos(request.data, 'codigo_cliente', 'documento')
    if campos is None:
        return _error('Datos inválidos.', status.HTTP_400_BAD_REQUEST)
    numero = _codigo_valido(campos['codigo_cliente'])
    if numero is None:
        return _error_codigo()
    datos, error = _validar_comun(numero, campos['documento'])
    if error is not None:
        return error
    return Response({
        'numero_cliente': numero,
        'nombre': datos['nombre'],
    })


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([ActivacionRateThrottle])
def enviar(request):
    campos = _leer_campos(
        request.data, 'codigo_cliente', 'documento', 'email', 'whatsapp')
    if campos is None:
        return _error('Datos inválidos.', status.HTTP_400_BAD_REQUEST)
    numero = _codigo_valido(campos['codigo_cliente'])
    if numero is None:
        return _error_codigo()
    email = campos['email'].strip()
    whatsapp_raw = campos['whatsapp'].strip()
    if not email or not whatsapp_raw:
        return _error('Completá código de cliente, email y WhatsApp.',
                      status.HTTP_400_BAD_REQUEST)
    if len(email) > 254:
        return _error('El email no es válido.', status.HTTP_400_BAD_REQUEST)
    try:
        validate_email(email)
    except ValidationError:
        return _error('El email no es válido.', status.HTTP_400_BAD_REQUEST)
    whatsapp = normalize_phone_ar(whatsapp_raw)
    if whatsapp is None:
        return _error('El WhatsApp no es válido. Usá un móvil argentino, ej: 11-1234-5678.',
                      status.HTTP_400_BAD_REQUEST)

    datos, error = _validar_comun(numero, campos['documento'])
    if error is not None:
        return error

    cfg = _otp_settings()
    try:
        solicitud, otp = _preparar_envio(numero, email, whatsapp, reabrir_consumida=True)
    except _Espera as espera:
        return _error(
            f'Ya te enviamos un código. Podés pedir otro en {espera.segundos} segundos.',
            status.HTTP_429_TOO_MANY_REQUESTS, reintentar_en=espera.segundos)
    except _LimiteEnvios:
        return _error(MSG_BLOQUEADO, status.HTTP_429_TOO_MANY_REQUESTS, 'bloqueado')

    canales = _enviar_codigo(solicitud, datos['nombre'], otp)
    logger.info('Activación OTP enviada a cliente %s (email=%s whatsapp=%s)',
                numero, canales['email'], canales['whatsapp'])
    return Response({
        'message': 'Te enviamos un código de verificación por email y WhatsApp.',
        'expira_en': cfg['expira_seg'],
        'canales': {'email': canales['email'], 'whatsapp': canales['whatsapp']},
        'email_enmascarado': _enmascarar_email(email),
        'whatsapp_enmascarado': _enmascarar_whatsapp(whatsapp),
    }, status=status.HTTP_202_ACCEPTED)


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([ActivacionRateThrottle])
def reenviar(request):
    campos = _leer_campos(request.data, 'codigo_cliente')
    if campos is None:
        return _error('Datos inválidos.', status.HTTP_400_BAD_REQUEST)
    numero = _codigo_valido(campos['codigo_cliente'])
    if numero is None:
        return _error_codigo()
    cliente = _cliente_local(numero)
    if cliente is not None and cliente.user.has_usable_password():
        return _error_ya_activa()
    solicitud = _solicitud(numero)
    if (solicitud is None or solicitud.consumida_at or not solicitud.codigo_hash
            or not solicitud.email or not solicitud.whatsapp):
        return _error_sin_pendiente()
    if (solicitud.primer_envio_at is not None
            and timezone.now() - solicitud.primer_envio_at > VENTANA_REENVIO):
        return _error('Pasó demasiado tiempo desde el primer envío. Volvé a empezar la activación.',
                      status.HTTP_409_CONFLICT)

    cfg = _otp_settings()
    try:
        solicitud, otp = _preparar_envio(numero, solicitud.email, solicitud.whatsapp)
    except _Espera as espera:
        return _error(f'Podés pedir otro código en {espera.segundos} segundos.',
                      status.HTTP_429_TOO_MANY_REQUESTS, reintentar_en=espera.segundos)
    except _SinPendiente:
        return _error_sin_pendiente()
    except _LimiteEnvios:
        return _error(MSG_BLOQUEADO, status.HTTP_429_TOO_MANY_REQUESTS, 'bloqueado')
    canales = _enviar_codigo(solicitud, _nombre_conocido(numero), otp)
    return Response({
        'message': 'Te enviamos un código nuevo por email y WhatsApp.',
        'expira_en': cfg['expira_seg'],
        'canales': {'email': canales['email'], 'whatsapp': canales['whatsapp']},
        'email_enmascarado': _enmascarar_email(solicitud.email),
        'whatsapp_enmascarado': _enmascarar_whatsapp(solicitud.whatsapp),
    }, status=status.HTTP_202_ACCEPTED)


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([ActivacionRateThrottle])
def verificar(request):
    campos = _leer_campos(request.data, 'codigo_cliente', 'otp')
    if campos is None:
        return _error('Datos inválidos.', status.HTTP_400_BAD_REQUEST)
    numero = _codigo_valido(campos['codigo_cliente'])
    if numero is None:
        return _error_codigo()
    cliente = _cliente_local(numero)
    if cliente is not None and cliente.user.has_usable_password():
        return _error_ya_activa()
    solicitud = _solicitud(numero)
    if solicitud is None or solicitud.consumida_at or not solicitud.codigo_hash:
        return _error_sin_pendiente()
    _, error = _validar_otp(solicitud, campos['otp'])
    if error:
        return _error(error, status.HTTP_400_BAD_REQUEST)
    return Response({'ok': True, 'message': 'Código correcto. Creá tu contraseña.'})


@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([ActivacionRateThrottle])
def confirmar(request):
    campos = _leer_campos(
        request.data, 'codigo_cliente', 'otp', 'username', 'password1', 'password2')
    if campos is None:
        return _error('Datos inválidos.', status.HTTP_400_BAD_REQUEST)
    numero = _codigo_valido(campos['codigo_cliente'])
    if numero is None:
        return _error_codigo()
    password1 = campos['password1']
    password2 = campos['password2']
    if not password1 or not password2:
        return _error('Escribí la contraseña dos veces.', status.HTTP_400_BAD_REQUEST)
    if password1 != password2:
        return _error('Las contraseñas no coinciden.', status.HTTP_400_BAD_REQUEST)
    otp = campos['otp'].strip()

    cliente = _cliente_local(numero)
    if cliente is not None and cliente.user.has_usable_password():
        return _error_ya_activa()
    solicitud = _solicitud(numero)
    if solicitud is None or solicitud.consumida_at or not solicitud.codigo_hash:
        return _error_sin_pendiente()
    _, error_otp = _validar_otp(solicitud, otp)
    if error_otp:
        return _error(error_otp, status.HTTP_400_BAD_REQUEST)

    try:
        datos = buscar_en_padron(numero)
    except PadronNoDisponible:
        return _error_padron()
    if datos is None or not datos.get('habilitado'):
        motivo = 'sin_padron' if datos is None else 'inhabilitado'
        logger.info('Activación %s: requiere ventas (%s)', numero, motivo)
        return _error_requiere_ventas()

    User = get_user_model()
    usuario_actual = cliente.user if cliente is not None else User.objects.filter(username=numero).first()
    username_final, error_username = _validar_username(
        campos['username'], numero, usuario_actual)
    if error_username:
        return _error(error_username, status.HTTP_400_BAD_REQUEST)

    usuario_para_validar = usuario_actual or User(
        username=username_final, first_name=(datos.get('nombre') or '')[:30])
    try:
        validate_password(password1, usuario_para_validar)
    except ValidationError as exc:
        return _error(' '.join(exc.messages), status.HTTP_400_BAD_REQUEST)

    ficha = _datos_ficha(datos)
    if cliente is None and (ficha['localidad'] is None or ficha['condicion'] is None):
        logger.info('Activación %s: requiere ventas (faltan defaults de ficha)', numero)
        return _error_requiere_ventas()

    try:
        with transaction.atomic():
            from .models import Cliente, RegistroSesion, SolicitudActivacion

            solicitud_lock = (SolicitudActivacion.objects.select_for_update()
                              .filter(pk=solicitud.pk).first())
            if solicitud_lock is None or solicitud_lock.consumida_at is not None:
                raise _ErrorConfirmacion(409, MSG_SIN_PENDIENTE)
            if (solicitud_lock.expira_at is None
                    or solicitud_lock.expira_at <= timezone.now()
                    or not secrets.compare_digest(
                        solicitud_lock.codigo_hash or '',
                        _hash_otp(otp, solicitud_lock.salt))):
                raise _ErrorConfirmacion(
                    400, 'El código venció o no es correcto. Pedí uno nuevo.')

            cliente_lock = (Cliente.objects.select_for_update().select_related('user')
                            .filter(numero_cliente=numero).first())
            if cliente_lock is not None and cliente_lock.user.has_usable_password():
                raise _ErrorConfirmacion(409, MSG_YA_ACTIVA, 'ya_activa')

            if cliente_lock is not None:
                usuario = cliente_lock.user
            elif usuario_actual is not None:
                usuario = User.objects.select_for_update().filter(pk=usuario_actual.pk).first()
            else:
                usuario = None

            if usuario is not None:
                if not usuario.is_active or usuario.is_staff or usuario.is_superuser:
                    raise _ErrorConfirmacion(409, MSG_REQUIERE_VENTAS, 'requiere_ventas')
                if usuario.has_usable_password():
                    raise _ErrorConfirmacion(409, MSG_YA_ACTIVA, 'ya_activa')
                if (User.objects.filter(username=username_final)
                        .exclude(pk=usuario.pk).exists()):
                    raise _ErrorConfirmacion(
                        400, 'Ese nombre de usuario ya está en uso. Elegí otro.')
                usuario.username = username_final
                usuario.email = solicitud_lock.email
                usuario.set_password(password1)
                usuario.save()
            else:
                if User.objects.filter(username=username_final).exists():
                    raise _ErrorConfirmacion(
                        400, 'Ese nombre de usuario ya está en uso. Elegí otro.')
                usuario = User.objects.create_user(
                    username=username_final,
                    email=solicitud_lock.email,
                    password=password1,
                    first_name=ficha['nombre'][:30],
                )

            if cliente_lock is None:
                Cliente.objects.create(
                    user=usuario,
                    numero_cliente=numero,
                    nombre=ficha['nombre'] or numero,
                    lista_precio=ficha['lista'],
                    codigo_localidad=ficha['localidad'],
                    condicion_pago=ficha['condicion'],
                    tipo_responsable_iva=ficha['tipo_iva'],
                    regimen_percepcion=ficha['percepcion'],
                    cuit=ficha['cuit'] or None,
                    direccion=ficha['direccion'],
                    whatsapp=solicitud_lock.whatsapp,
                    whatsapp_verificado=True,
                    alta_automatica=True,
                )
                cliente = Cliente.objects.get(numero_cliente=numero)
            else:
                cliente = cliente_lock
                cliente.whatsapp = solicitud_lock.whatsapp
                cliente.whatsapp_verificado = True
                cliente.save(update_fields=['whatsapp', 'whatsapp_verificado'])

            solicitud_lock.consumida_at = timezone.now()
            solicitud_lock.save(update_fields=['consumida_at', 'actualizada_at'])
    except _ErrorConfirmacion as exc:
        logger.info('Activación %s: confirmación rechazada (%s)',
                    numero, exc.code or 'error')
        return exc.response()
    except IntegrityError:
        logger.warning('Activación %s: confirmación duplicada', numero)
        return _error(MSG_SIN_PENDIENTE, status.HTTP_409_CONFLICT)
    except OperationalError as exc:
        if 'lock' not in str(exc).lower():
            raise
        logger.warning('Activación %s: base ocupada al confirmar', numero)
        return _error(MSG_SIN_PENDIENTE, status.HTTP_409_CONFLICT)

    # Login automático: mismo payload que el login normal.
    refresh = RefreshToken.for_user(usuario)
    ip = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0] or request.META.get('REMOTE_ADDR')
    sesion = RegistroSesion.objects.create(
        usuario=usuario, cliente=cliente,
        ip_address=ip, user_agent=request.META.get('HTTP_USER_AGENT', ''),
    )
    logger.info('Cuenta activada para cliente %s', numero)
    # La bienvenida va fuera de la transacción y nunca bloquea la respuesta.
    bienvenida = _enviar_bienvenida(cliente)
    logger.info('Bienvenida enviada a cliente %s (email=%s whatsapp=%s)',
                numero, bienvenida.get('email'), bienvenida.get('whatsapp'))
    return Response({
        'refresh': str(refresh),
        'access': str(refresh.access_token),
        'user': {
            'id': usuario.id,
            'username': usuario.username,
            'email': usuario.email,
            'first_name': usuario.first_name,
            'last_name': usuario.last_name,
            'is_staff': usuario.is_staff,
            'is_superuser': usuario.is_superuser,
        },
        'session_id': sesion.id,
    })
