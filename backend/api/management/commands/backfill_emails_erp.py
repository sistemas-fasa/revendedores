"""Completa el email vacío de usuarios del portal con el del ERP (base `fasa`).

El staff vio la grilla de clientes con la columna Email vacía: el portal guarda
el email en `auth_user.email` y solo se carga cuando el cliente se activa
(escribe lo que él mismo declara). La base contable del ERP sí tiene emails en
`emailcliente(correo)`, con clave `cliente` char(5) igual al `numero_cliente`
del portal. Se excluyen filas con `baja_news = 1` y correos vacíos/inválidos.
Segunda fuente: `clientes.CORREO` con clave exacta ZONA+CLIENTE (solo donde
emailcliente no tenía nada).

Si un cliente tiene varias filas se elige por tipo (`tipocorreo`): PRINCIPAL
(11) > FACTURA ELECTRONICA (34) > FACTURACION (22) > PARTICULAR (10) >
CTA.CTE. (1) > resto.

Solo toca usuarios con email vacío. Nunca pisa un email ya cargado y nunca
asigna un email que otro usuario ya tenga (se omite y se reporta).

NOTA: `clientes.CLIENTE` solo (sin ZONA) NO sirve como clave: es varchar(4)
y colisiona entre clientes distintos (ej. '7877' aparece 4 veces). Siempre se
usa la clave exacta ZONA+CLIENTE.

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
    '-', '--', 'n/a', 'na', 'no', 's/d', 's-d', 's d', 'no tiene',
    'no posee', 'sin email', 'sin correo', 'sin mail', 'ninguno', 'nd',
}

# Orden de preferencia de tipocorreo (ver tabla fasa.tipocorreo).
TIPOS_PRIORIDAD = [11, 34, 22, 10, 1]
TIPOS_NOMBRE = {
    1: 'CTA.CTE.', 2: 'VENTAS', 7: 'PEDIDOS', 9: 'ADMINISTRACION',
    10: 'PARTICULAR', 11: 'PRINCIPAL', 22: 'FACTURACION',
    32: 'PAGOS', 34: 'FACTURA ELECTRONICA',
}


def _tipo_nombre(tipo_id):
    try:
        return TIPOS_NOMBRE.get(int(tipo_id), f'tipo {tipo_id}')
    except (TypeError, ValueError):
        return f'tipo {tipo_id}'


def _email_valido(raw):
    """Limpia y valida un email del ERP. Devuelve el email o None."""
    if raw is None:
        return None
    email = str(raw).strip().lower()
    if not email or email in PLACEHOLDERS or ' ' in email or len(email) > 254:
        return None
    if not EMAIL_RE.match(email):
        return None
    return email


def _prioridad_tipo(tipo_id):
    try:
        return TIPOS_PRIORIDAD.index(int(tipo_id))
    except (TypeError, ValueError):
        return len(TIPOS_PRIORIDAD)


def _cargar_emails_erp(cursor, numeros=None):
    """Devuelve (por_cliente, por_correo, alternativas).

    `por_cliente`: {codigo: (email, fuente)} desde `emailcliente` (clave de
    5 = numero_cliente del portal), mejor tipo primero.
    `por_correo`: {codigo: (email, 'clientes.CORREO')} desde la tabla
    `clientes` con clave exacta ZONA+CLIENTE (solo donde emailcliente no
    tenía nada).
    `alternativas`: clientes con más de un email distinto en emailcliente.
    """
    if numeros:
        ph = ','.join(['%s'] * len(numeros))
        cursor.execute(
            'SELECT cliente, correo, idTipoCorreo, idCorreoCliente '
            'FROM emailcliente WHERE baja_news = 0 AND cliente IN (%s)' % ph,
            numeros,
        )
    else:
        cursor.execute(
            'SELECT cliente, correo, idTipoCorreo, idCorreoCliente '
            'FROM emailcliente WHERE baja_news = 0'
        )
    candidatos = {}
    for cliente, correo, tipo_id, correo_id in cursor.fetchall():
        clave = (cliente or '').strip()
        email = _email_valido(correo)
        if not clave or not email:
            continue
        candidatos.setdefault(clave, []).append((email, tipo_id, correo_id or 0))

    por_cliente = {}
    alternativas = {}
    for clave, filas in candidatos.items():
        filas.sort(key=lambda f: (_prioridad_tipo(f[1]), f[2]))
        por_cliente[clave] = (filas[0][0], f'emailcliente/{_tipo_nombre(filas[0][1])}')
        distintos = {f[0] for f in filas[1:]} - {filas[0][0]}
        if distintos:
            alternativas[clave] = len(distintos)

    if numeros:
        ph = ','.join(['%s'] * len(numeros))
        cursor.execute(
            'SELECT CONCAT(ZONA, CLIENTE), CORREO FROM clientes '
            'WHERE CONCAT(ZONA, CLIENTE) IN (%s)' % ph,
            numeros,
        )
    else:
        cursor.execute('SELECT CONCAT(ZONA, CLIENTE), CORREO FROM clientes')
    por_correo = {}
    for clave, correo in cursor.fetchall():
        clave = (clave or '').strip()
        email = _email_valido(correo)
        if clave and email and clave not in por_cliente:
            por_correo.setdefault(clave, (email, 'clientes.CORREO'))

    return por_cliente, por_correo, alternativas


class Command(BaseCommand):
    help = (
        'Completa auth_user.email vacío con el email del ERP (base fasa, '
        'tabla emailcliente). Sin --apply solo informa.'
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
            por_cliente, por_correo, alternativas = _cargar_emails_erp(
                cursor, numeros or None)

        asignados_esta_corrida = set()
        aplicados = []
        omitidos = []  # (numero, nombre, motivo)
        sin_erp = []

        for cliente in objetivos:
            numero = cliente.numero_cliente
            hallado = por_cliente.get(numero) or por_correo.get(numero)
            if not hallado:
                sin_erp.append((numero, cliente.nombre))
                continue
            email, fuente = hallado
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

        if alternativas:
            self.stdout.write(self.style.WARNING(
                f'Clientes con mas de un email distinto en emailcliente: '
                f'{len(alternativas)} (se uso el de mayor prioridad). Ej: '
                + ', '.join(sorted(alternativas)[:10])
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
