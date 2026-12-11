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

    def __init__(self, emailcliente_rows, clientes_rows=()):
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
    def _run(self, rows, *args, **kwargs):
        clientes_rows = kwargs.pop('clientes_rows', ())
        conns = {'fasa': FakeFasaConnection(FakeCursor(rows, clientes_rows))}
        out = StringIO()
        with patch.object(backfill_emails_erp, 'connections', conns):
            call_command('backfill_emails_erp', *args, stdout=out)
        return out.getvalue()

    def test_dry_run_no_guarda(self):
        _crear_cliente('37877', 'u37877')
        salida = self._run([('37877', 'cli@mail.com', 11, 1)])
        self.assertIn('DRY-RUN', salida)
        self.assertEqual(User.objects.get(username='u37877').email, '')

    def test_apply_completa_desde_emailcliente(self):
        _crear_cliente('37877', 'u37877')
        salida = self._run([('37877', '  CLI@mail.com  ', 10, 1)], '--apply')
        self.assertEqual(User.objects.get(username='u37877').email, 'cli@mail.com')
        self.assertIn('Emails actualizados: 1', salida)

    def test_prefiere_principal_antes_que_particular(self):
        _crear_cliente('37877', 'u37877')
        self._run([
            ('37877', 'part@mail.com', 10, 1),
            ('37877', 'princ@mail.com', 11, 2),
        ], '--apply')
        self.assertEqual(User.objects.get(username='u37877').email, 'princ@mail.com')

    def test_omite_duplicados_e_invalidos_y_cuenta_sin_erp(self):
        _crear_cliente('37877', 'u37877')  # duplicado con otro usuario
        _crear_cliente('37874', 'u37874', email='usado@mail.com')
        _crear_cliente('37875', 'u37875')  # sin nada en ERP
        _crear_cliente('37872', 'u37872')  # correo inválido en ERP
        salida = self._run([
            ('37877', 'USADO@mail.com', 11, 1),
            ('37872', 'no tiene', 10, 2),
        ], '--apply')
        self.assertEqual(User.objects.get(username='u37877').email, '')
        self.assertEqual(User.objects.get(username='u37872').email, '')
        self.assertIn('Omitidos (duplicados): 1', salida)
        self.assertIn('Sin email en ERP: 2', salida)

    def test_no_pisa_email_existente(self):
        _crear_cliente('37877', 'u37877', email='propio@mail.com')
        self._run([('37877', 'erp@mail.com', 11, 1)], '--apply')
        self.assertEqual(User.objects.get(username='u37877').email, 'propio@mail.com')

    def test_filtro_numeros(self):
        _crear_cliente('37877', 'u37877')
        _crear_cliente('37875', 'u37875')
        self._run([('37877', 'a@mail.com', 11, 1)], '--apply', '--numeros', '37877')
        self.assertEqual(User.objects.get(username='u37877').email, 'a@mail.com')
        self.assertEqual(User.objects.get(username='u37875').email, '')

    def test_fallback_clientes_correo_zona_mas_cliente(self):
        _crear_cliente('37877', 'u37877')
        salida = self._run(
            [], '--apply', clientes_rows=[('37877', 'zona@mail.com')]
        )
        self.assertEqual(User.objects.get(username='u37877').email, 'zona@mail.com')
        self.assertIn('clientes.CORREO', salida)

    def test_emailcliente_gana_a_clientes_correo(self):
        _crear_cliente('37877', 'u37877')
        self._run(
            [('37877', 'ec@mail.com', 10, 1)], '--apply',
            clientes_rows=[('37877', 'zona@mail.com')],
        )
        self.assertEqual(User.objects.get(username='u37877').email, 'ec@mail.com')
