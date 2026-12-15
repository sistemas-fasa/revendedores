"""Envío de notificaciones de pedidos con estado persistente por destinatario."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone

from api.models import Pedido

logger = logging.getLogger('api')


def _registrar_intento(pedido, destino):
    campo_intentos = f'email_{destino}_intentos'
    setattr(pedido, campo_intentos, getattr(pedido, campo_intentos) + 1)
    setattr(pedido, f'email_{destino}_estado', 'PENDIENTE')
    setattr(pedido, f'email_{destino}_ultimo_error', '')
    pedido.save(update_fields=[campo_intentos, f'email_{destino}_estado', f'email_{destino}_ultimo_error'])


def _registrar_exito(pedido, destino):
    setattr(pedido, f'email_{destino}_estado', 'ENVIADO')
    setattr(pedido, f'email_{destino}_enviado_at', timezone.now())
    setattr(pedido, f'email_{destino}_ultimo_error', '')
    pedido.save(update_fields=[f'email_{destino}_estado', f'email_{destino}_enviado_at', f'email_{destino}_ultimo_error'])


def _registrar_error(pedido, destino, exc):
    setattr(pedido, f'email_{destino}_estado', 'FALLIDO')
    setattr(pedido, f'email_{destino}_ultimo_error', str(exc)[:2000])
    pedido.save(update_fields=[f'email_{destino}_estado', f'email_{destino}_ultimo_error'])
    logger.exception('Error enviando email %s para pedido %s', destino, pedido.id)


def enviar_notificaciones_pedido(pedido_id, destinos=('cliente', 'ventas')):
    pedido = Pedido.objects.select_related('user').get(pk=pedido_id)
    snapshot = pedido.cliente_snapshot or {}
    numero_cliente = snapshot.get('numero_cliente') or ''
    nombre_cliente = snapshot.get('nombre') or pedido.user.username
    modalidad = pedido.get_modalidad_display()
    condicion = snapshot.get('condicion_pago_nombre') or 'A confirmar'
    observaciones = snapshot.get('observaciones') or 'Sin observaciones'
    resultados = {}

    # Detalle para la versión texto plano (muchos clientes de correo la muestran primero).
    # Incluye descripción y unidad para que se vea la medida (ej: chapa de 4m).
    lineas_detalle = []
    for it in pedido.items.select_related('articulo').all():
        art = it.articulo
        desc = (getattr(art, 'descripcion', '') or '').strip()
        unidad = (getattr(art, 'unidad', '') or '').strip() or '-'
        parte_desc = f' | {desc}' if desc else ''
        lineas_detalle.append(
            f'- {art.nombre} ({art.clave}){parte_desc} | Unidad: {unidad} '
            f'| Cant: {it.cantidad} | P.Unit: ${it.precio_unitario} | Subtotal: ${it.subtotal}'
        )
    detalle = '\n'.join(lineas_detalle) if lineas_detalle else '(sin items)'

    for destino in destinos:
        _registrar_intento(pedido, destino)
        try:
            if destino == 'cliente':
                destinatario = snapshot.get('email') or pedido.user.email
                if not destinatario:
                    raise ValueError('El cliente no tiene email configurado.')
                subject = f'[FASA] Pedido recibido #{pedido.id}'
                html = render_to_string('emails/confirmacion_pedido_cliente.html', {'pedido': pedido})
                plain = (
                    f'FASA recibió tu pedido #{pedido.id}. Total estimado: ${pedido.total}. '
                    f'Modalidad: {modalidad}. Condición de pago: {condicion}. '
                    'No se realizó ningún pago online. Ventas confirmará stock, precio final y condiciones.\n'
                    f'Detalle:\n{detalle}'
                )
            elif destino == 'ventas':
                destinatario = settings.EMAIL_RECIPIENT
                if not destinatario:
                    raise ValueError('EMAIL_RECIPIENT no está configurado.')
                subject = f'[FASA] Nuevo pedido #{pedido.id} — Cliente {numero_cliente} — {nombre_cliente}'
                html = render_to_string('emails/notificacion_pedido_vendedor.html', {'pedido': pedido})
                plain = (
                    f'Nuevo pedido #{pedido.id} de {nombre_cliente} (cliente {numero_cliente}). '
                    f'Total estimado: ${pedido.total}. Modalidad: {modalidad}. '
                    f'Condición: {condicion}. Observaciones: {observaciones}.\n'
                    f'Detalle:\n{detalle}'
                )
            else:
                raise ValueError(f'Destino de notificación desconocido: {destino}')

            send_mail(
                subject,
                plain,
                settings.DEFAULT_FROM_EMAIL,
                [destinatario],
                html_message=html,
                fail_silently=False,
            )
            _registrar_exito(pedido, destino)
            resultados[destino] = {'estado': 'ENVIADO', 'error': ''}
        except Exception as exc:
            _registrar_error(pedido, destino, exc)
            resultados[destino] = {'estado': 'FALLIDO', 'error': str(exc)}

    return resultados
