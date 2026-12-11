"""Tests de backfill_emails_erp: completa emails vacíos desde el ERP."""

from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from api.management.commands import backfill_emails_erp
from api.models import Cliente, FormaPago, Localidades


class FakeCursor:
    """Cursor falso de la base fasa: responde según la tabla consultada."""

    def __init__(self, emailcliente_rows, clientes_rows):
        self.emailcliente_rows = emailcliente_rows
        self.clientes_rows = clientes_rows
        self.last_sql = ''

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.last_sql = sql

    def fetchall(self):
        if 'emailcliente' in self.last_sql:
            return self.emailcliente_rows
        return self.clientes_rows


class FakeFasaConnection:
    def __init__(self, cursor):
        self._cursor = cursor

    def cursor(self):
        return self._cursor


def _crear_cliente(numero, username, email=''):
    user = User.objects.create(username=username, email=email)
    user.set_unusable_password()
    user.save()
    loc, _ = Localidades.objects.get_or_create(codigo='9999', defaults={'nombre': 'Prueba'})
    pago, _ = FormaPago.objects.get_or_create(
        id='99', defaults={'nombre': 'Contado', 'descuento': 0, 'punitorio': 0})
    return Cliente.objects.create(
        user=user, numero_cliente=numero, nombre=f'Cliente {numero}',
        lista_precio='1', codigo_localidad=loc, condicion_pago=pago,
        tipo_responsable_iva='C',
    )


class BackfillEmailsErpTests(TestCase):
    def _run(self, fake_cursor, *args):
        conns = {'fasa': FakeFasaConnection(fake_cursor)}
        out = StringIO()
        with patch.object(backfill_emails_erp, 'connections', conns):
            call_command('backfill_emails_erp', *args, stdout=out)
        return out.getvalue()

    def test_dry_run_no_guarda(self):
        _crear_cliente('37877', 'u37877')
        fake = FakeCursor([('37877', 'cli@mail.com')], [])
        salida = self._run(fake)
        self.assertIn('DRY-RUN', salida)
        self.assertEqual(User.objects.get(username='u37877').email, '')

    def test_apply_completa_desde_emailcliente(self):
        _crear_cliente('37877', 'u37877')
        fake = FakeCursor([('37877', '  CLI@mail.com  ')], [])
        salida = self._run(fake, '--apply')
        self.assertEqual(User.objects.get(username='u37877').email, 'cli@mail.com')
        self.assertIn('Emails actualizados: 1', salida)

    def test_fallback_clientes_y_omisiones(self):
        _crear_cliente('37877', 'u37877')  # solo en clientes.CORREO
        c_sin = _crear_cliente('37875', 'u37875')  # sin nada en ERP
        _crear_cliente('37874', 'u37874', email='usado@mail.com')
        _crear_cliente('37873', 'u37873')  # email duplicado con otro usuario
        _crear_cliente('37872', 'u37872')  # correo inválido en ERP
        fake = FakeCursor(
            [('37873', 'USADO@mail.com'), ('37872', 'no tiene')],
            [('37877', 'fallback@mail.com')],
        )
        salida = self._run(fake, '--apply')
        self.assertEqual(User.objects.get(username='u37877').email, 'fallback@mail.com')
        self.assertEqual(User.objects.get(username='u37875').email, '')
        self.assertEqual(User.objects.get(username='u37873').email, '')
        self.assertEqual(User.objects.get(username='u37872').email, '')
        self.assertIn('Omitidos (duplicados): 1', salida)
        self.assertIn('Sin email en ERP: 2', salida)
        c_sin.refresh_from_db()

    def test_no_pisa_email_existente(self):
        _crear_cliente('37877', 'u37877', email='propio@mail.com')
        fake = FakeCursor([('37877', 'erp@mail.com')], [])
        self._run(fake, '--apply')
        self.assertEqual(User.objects.get(username='u37877').email, 'propio@mail.com')
