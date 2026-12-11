"""Completa el email vacío de usuarios del portal con el del ERP (base `fasa`).

El staff vio la grilla de clientes con la columna Email vacía: el portal guarda
el email en `auth_user.email` y solo se carga cuando el cliente se activa
(escribe lo que él mismo declara). La base contable del ERP sí tiene emails:

  1. `emailcliente(correo)` — clave `cliente` char(5), igual al `numero_cliente`
     del portal. Se excluyen filas con `baja_news = 1`.
  2. Fallback `clientes.CORREO` — clave `CLIENTE`, matcheo normalizado
     (sin ceros a la izquierda).

Solo toca usuarios con email vacío. Nunca pisa un email ya cargado y nunca
asigna un email que otro usuario ya tenga (se omite y se reporta).

Uso:
    python manage.py backfill_emails_erp                      # dry-run: informa
    python manage.py backfill_emails_erp --apply              # aplica
    python manage.py backfill_emails_erp --numeros 37877,37179
    python manage.py backfill_emails_erp --apply --limite 200
"""

import logging
import re

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import connections

from api.models import Cliente

logger = logging.getLogger('api')

EMAIL_RE = re.compile(r'^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$')
PLACEHOLDERS = {
    '', '-', '--', 'n/a', 'na', 'no', 's/d', 's-d', 's d', 'no tiene',
    'no posee', 'sin email', 'sin correo', 'sin mail', 'ninguno', 'nd',
}


def _normalizar_codigo(codigo):
    """'00040' -> '40'. Para matchear claves ERP de distinto ancho."""
    texto = (codigo or '').strip()
    return texto.lstrip('0') or '0'


def _email_valido(raw):
    """Limpia y valida un email del ERP. Devuelve el email o None."""
    if raw is None:
        return None
    email = str(raw).strip().lower()
    if email in PLACEHOLDERS or ' ' in email or len(email) > 254:
        return None
    if not EMAIL_RE.match(email):
        return None
    return email


def _cargar_emails_erp(cursor, numeros=None):
    """Devuelve (por_cliente_ec, por_cliente_cl): dicts codigo -> email.

    `por_cliente_ec`: de `emailcliente` (clave exacta de 5). Si un cliente
    tiene varias filas se queda con la primera válida (ordenada por
    idTipoCorreo) y cuenta cuántas alternativas había.
    `por_cliente_cl`: de `clientes.CORREO` con clave normalizada (fallback).
    """
    por_cliente_ec = {}
    alternativas_ec = {}
    if numeros:
        ph = ','.join(['%s'] * len(numeros))
        cursor.execute(
            'SELECT cliente, correo FROM emailcliente '
            'WHERE baja_news = 0 AND cliente IN (%s) '
            'ORDER BY cliente, idTipoCorreo, idCorreoCliente' % ph,
            numeros,
        )
    else:
        cursor.execute(
            'SELECT cliente, correo FROM emailcliente '
            'WHERE baja_news = 0 '
            'ORDER BY cliente, idTipoCorreo, idCorreoCliente'
        )
    for cliente, correo in cursor.fetchall():
        clave = (cliente or '').strip()
        email = _email_valido(correo)
        if clave not in por_cliente_ec and email:
            por_cliente_ec[clave] = email
        elif email:
            alternativas_ec[clave] = alternativas_ec.get(clave, 0) + 1

    por_cliente_cl = {}
    if numeros:
        variantes = set()
        for n in numeros:
            variantes.add(n)
            variantes.add(_normalizar_codigo(n))
        ph = ','.join(['%s'] * len(variantes))
        cursor.execute(
            'SELECT CLIENTE, CORREO FROM clientes WHERE CLIENTE IN (%s)' % ph,
            sorted(variantes),
        )
        filas = cursor.fetchall()
    else:
        cursor.execute('SELECT CLIENTE, CORREO FROM clientes')
        filas = cursor.fetchall()
    for cliente, correo in filas:
        email = _email_valido(correo)
        if not email:
            continue
        clave_norm = _normalizar_codigo(cliente)
        # La primera válida gana; el ERP no debería tener duplicados.
        por_cliente_cl.setdefault(clave_norm, email)

    return por_cliente_ec, por_cliente_cl, alternativas_ec


class Command(BaseCommand):
    help = (
        'Completa auth_user.email vacío con el email del ERP (base fasa). '
        'Sin --apply solo informa.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Aplica los cambios (sin esto es dry-run).',
        )
        parser.add_argument(
            '--numeros',
            default='',
            help='Solo estos numeros de cliente, separados por coma.',
        )
        parser.add_argument(
            '--limite',
            type=int,
            default=0,
            help='Tope de clientes a procesar (0 = sin tope).',
        )
        parser.add_argument(
            '--todo',
            action='store_true',
            help='Muestra el detalle de todos (sin esto, topea en 50).',
        )

    def handle(self, *args, **options):
        if 'fasa' not in settings.DATABASES:
            self.stdout.write(self.style.ERROR('No hay alias fasa en DATABASES.'))
            return

        aplicar = options['apply']
        limite = options['limite'] or 0
        mostrar_todo = options['todo']
        numeros = [n.strip() for n in (options['numeros'] or '').split(',') if n.strip()]

        if aplicar:
            self.stdout.write(self.style.WARNING('Modo APPLY: se guardaran cambios.'))
        else:
            self.stdout.write(self.style.WARNING('Modo DRY-RUN: no se guardara nada.'))

        qs = Cliente.objects.select_related('user').order_by('numero_cliente')
        if numeros:
            qs = qs.filter(numero_cliente__in=numeros)
        objetivos = [c for c in qs if not (c.user.email or '').strip()]
        if limite:
            objetivos = objetivos[:limite]

        existentes = {
            (e or '').strip().lower()
            for e in User.objects.exclude(email='').values_list('email', flat=True)
        }

        with connections['fasa'].cursor() as cursor:
            por_ec, por_cl, alternativas = _cargar_emails_erp(cursor, numeros or None)

        asignados_esta_corrida = set()
        aplicados = []
        omitidos = []  # (numero, nombre, motivo)
        sin_erp = []

        for cliente in objetivos:
            numero = cliente.numero_cliente
            email = por_ec.get(numero)
            fuente = 'emailcliente' if email else None
            if not email:
                email = por_cl.get(_normalizar_codigo(numero))
                fuente = 'clientes.CORREO' if email else None
            if not email:
                sin_erp.append((numero, cliente.nombre))
                continue
            if email in existentes or email in asignados_esta_corrida:
                omitidos.append((numero, cliente.nombre, f'duplicado ({email})'))
                continue
            if aplicar:
                cliente.user.email = email
                cliente.user.save(update_fields=['email'])
                existentes.add(email)
                asignados_esta_corrida.add(email)
                logger.info('backfill_emails_erp: %s <- %s (%s)', numero, email, fuente)
            aplicados.append((numero, cliente.nombre, email, fuente))

        detalle = (
            aplicados + [(n, nom, '-', m) for n, nom, m in omitidos]
            + [(n, nom, '-', 'sin email en ERP') for n, nom in sin_erp]
        )
        tope = len(detalle) if mostrar_todo else 50
        for numero, nombre, email, motivo in detalle[:tope]:
            self.stdout.write(f'  {numero} {nombre} <- {email} [{motivo}]')
        if len(detalle) > tope:
            self.stdout.write(f'  ... y {len(detalle) - tope} mas (usar --todo)')

        multi = {k: v for k, v in alternativas.items() if v}
        if multi:
            self.stdout.write(self.style.WARNING(
                f'Clientes con mas de un email en emailcliente: {len(multi)} '
                f'(se uso el primero por idTipoCorreo). Ej: '
                + ', '.join(sorted(multi)[:10])
            ))

        self.stdout.write('')
        self.stdout.write('=' * 60)
        self.stdout.write(f'Clientes sin email en portal: {len(objetivos)}')
        self.stdout.write(f'Con email en ERP: {len(aplicados) + len(omitidos)}')
        if aplicar:
            self.stdout.write(self.style.SUCCESS(f'Emails actualizados: {len(aplicados)}'))
        else:
            self.stdout.write(self.style.WARNING(
                f'DRY-RUN: se actualizarian {len(aplicados)}'
            ))
        self.stdout.write(f'Omitidos (duplicados): {len(omitidos)}')
        self.stdout.write(f'Sin email en ERP: {len(sin_erp)}')
