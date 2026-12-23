"""Tests del padrón del ERP y de la verificación de documento.

La tabla `clientes` se crea de verdad en la base `fasa` de prueba y las
consultas pasan por el mismo SQL que usa producción (sin mocks).
"""

from django.db import connections
from django.test import TestCase, override_settings

from api.erp_clientes import (
    MAX_CLIENTES_POR_CUIT,
    PadronNoDisponible,
    buscar_en_padron,
    documento_coincide,
    tiene_documento,
)

PADRON_DDL = """
CREATE TABLE IF NOT EXISTS clientes (
    ZONA VARCHAR(1) NOT NULL,
    CLIENTE VARCHAR(4) NOT NULL,
    NOMBRE VARCHAR(40),
    LISTA VARCHAR(1),
    LOC_COD VARCHAR(4),
    PAGO VARCHAR(2),
    REGIVA VARCHAR(4),
    percepcion CHAR(2),
    CUIT VARCHAR(13),
    DNI INTEGER,
    DOMICILIO VARCHAR(30),
    INHABILITA DATE,
    PRIMARY KEY (ZONA, CLIENTE)
)
"""


def crear_tabla_padron():
    with connections['fasa'].cursor() as cursor:
        cursor.execute(PADRON_DDL)


def borrar_padron():
    with connections['fasa'].cursor() as cursor:
        cursor.execute('DELETE FROM clientes')


def insertar_cliente(zona='0', cliente='0040', nombre='Cliente Prueba', lista='1',
                     loc='0001', pago='00', regiva='C', percepcion='',
                     cuit='', dni=0, domicilio='', inhabilita=None):
    with connections['fasa'].cursor() as cursor:
        cursor.execute(
            'INSERT INTO clientes (ZONA, CLIENTE, NOMBRE, LISTA, LOC_COD, PAGO, REGIVA, '
            'percepcion, CUIT, DNI, DOMICILIO, INHABILITA) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            [zona, cliente, nombre, lista, loc, pago, regiva, percepcion,
             cuit, dni, domicilio, inhabilita],
        )


class PadronDBTests(TestCase):
    databases = {'default', 'fasa'}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        crear_tabla_padron()

    def setUp(self):
        borrar_padron()

    def test_encuentra_por_zona_y_cliente_y_recorta_espacios(self):
        insertar_cliente(
            zona='0', cliente='0040', nombre='  Juan Pérez  ', lista='4 ',
            loc=' 0001', pago='00 ', regiva='F   ', percepcion='60',
            cuit=' 20-12345678-6 ', dni=12345678, domicilio=' Calle 1 ',
            inhabilita=None)
        datos = buscar_en_padron('40')
        self.assertIsNotNone(datos)
        self.assertEqual(datos['numero_cliente'], '00040')
        self.assertEqual(datos['nombre'], 'Juan Pérez')
        self.assertEqual(datos['lista'], '4')
        self.assertEqual(datos['localidad'], '0001')
        self.assertEqual(datos['pago'], '00')
        self.assertEqual(datos['regiva'], 'F')
        self.assertEqual(datos['percepcion'], '60')
        self.assertEqual(datos['cuit'], '20-12345678-6')
        self.assertEqual(datos['dni'], '12345678')
        self.assertEqual(datos['domicilio'], 'Calle 1')
        self.assertTrue(datos['habilitado'])

    def test_inexistente_devuelve_none(self):
        insertar_cliente()
        self.assertIsNone(buscar_en_padron('99998'))

    def test_numero_invalido_no_consulta(self):
        self.assertIsNone(buscar_en_padron('oscar'))
        self.assertIsNone(buscar_en_padron('123456'))

    def test_inhabilita_vacia_y_cero_esta_habilitado(self):
        insertar_cliente(zona='0', cliente='0041', inhabilita=None)
        self.assertTrue(buscar_en_padron('41')['habilitado'])
        insertar_cliente(zona='0', cliente='0042', inhabilita='0000-00-00')
        self.assertTrue(buscar_en_padron('42')['habilitado'])

    def test_inhabilita_con_fecha_no_esta_habilitado(self):
        insertar_cliente(zona='0', cliente='0043', inhabilita='2024-05-01')
        self.assertFalse(buscar_en_padron('43')['habilitado'])

    def test_si_la_base_falla_lanza_padron_no_disponible(self):
        with override_settings(ERP_CLIENTES_DB_ALIAS='default'):
            with self.assertRaises(PadronNoDisponible):
                buscar_en_padron('00040')

    def test_consulta_parametrizada_con_datos_del_padron(self):
        # El nombre con comilla llega intacto y no rompe la consulta.
        insertar_cliente(nombre="O'Neil")
        self.assertEqual(buscar_en_padron('00040')['nombre'], "O'Neil")
        # Un intento de inyección no es un código numérico: no se consulta.
        self.assertIsNone(buscar_en_padron("0' OR '1'='1"))
        self.assertEqual(buscar_en_padron('00040')['nombre'], "O'Neil")


class DocumentoCoincideTests(TestCase):
    def test_dni_contra_dni(self):
        self.assertTrue(documento_coincide('12345678', {'dni': 12345678}))
        self.assertTrue(documento_coincide('1234567', {'dni': 1234567}))
        self.assertFalse(documento_coincide('12345678', {'dni': 87654321}))

    def test_cuit_con_y_sin_guiones(self):
        datos = {'cuit': '20-12345678-6'}
        self.assertTrue(documento_coincide('20123456786', datos))
        self.assertTrue(documento_coincide('20-12345678-6', datos))
        datos = {'cuit': '20123456786'}
        self.assertTrue(documento_coincide('20-12345678-6', datos))

    def test_cruce_dni_contra_cuit_de_persona(self):
        for prefijo in ('20', '23', '24', '27'):
            datos = {'cuit': f'{prefijo}-12345678-6'}
            self.assertTrue(documento_coincide('12345678', datos), prefijo)
            self.assertTrue(documento_coincide(f'{prefijo}123456786', {'dni': 12345678}), prefijo)

    def test_cuit_de_empresa_no_cruza_con_dni(self):
        for prefijo in ('30', '33', '34'):
            datos = {'cuit': f'{prefijo}-12345678-9'}
            self.assertFalse(documento_coincide('12345678', datos), prefijo)
            self.assertFalse(documento_coincide(f'{prefijo}123456789', {'dni': 12345678}), prefijo)

    def test_ceros_y_ceros_a_la_izquierda(self):
        self.assertFalse(documento_coincide('0', {'dni': 0}))
        self.assertFalse(documento_coincide('00000000', {'dni': 0}))
        self.assertTrue(documento_coincide('01234567', {'dni': 1234567}))
        self.assertFalse(documento_coincide('000012345678', {'dni': 0}))

    def test_vacios_no_coinciden(self):
        self.assertFalse(documento_coincide('', {'cuit': '', 'dni': 0}))
        self.assertFalse(documento_coincide('12345678', {}))
        self.assertFalse(documento_coincide(None, {'dni': 12345678}))

    def test_digitos_todos_iguales_no_coinciden(self):
        self.assertFalse(documento_coincide('11111111', {'dni': 11111111}))
        self.assertFalse(documento_coincide('11111111111', {'cuit': '11111111111'}))

    def test_largos_invalidos(self):
        for ingresado in ('123456', '123456789', '1234567890', '123456789012'):
            self.assertFalse(documento_coincide(ingresado, {'dni': 12345678, 'cuit': '20123456786'}))

    def test_cuit_compartido_no_verifica_identidad_ni_cruzado(self):
        # Un CUIT repetido en más de 5 clientes es genérico: no sirve ni
        # directo, ni contra el DNI que contiene.
        datos = {'cuit': '20-87654321-9', 'dni': 12345678}
        compartidos = {'20876543219'}
        self.assertTrue(documento_coincide('20876543219', datos))
        self.assertTrue(documento_coincide('87654321', datos))
        self.assertFalse(documento_coincide('20876543219', datos, compartidos))
        self.assertFalse(documento_coincide('87654321', datos, compartidos))
        # El DNI propio del cliente sigue sirviendo.
        self.assertTrue(documento_coincide('12345678', datos, compartidos))


class TieneDocumentoTests(TestCase):
    databases = {'default', 'fasa'}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        crear_tabla_padron()

    def setUp(self):
        borrar_padron()

    def test_cuit_unico_sirve(self):
        insertar_cliente(cuit='20-12345678-6', dni=0)
        self.assertTrue(tiene_documento({'cuit': '20-12345678-6', 'dni': ''}))

    def test_dni_sirve(self):
        insertar_cliente(cuit='', dni=12345678)
        self.assertTrue(tiene_documento({'cuit': '', 'dni': '12345678'}))

    def test_sin_documentos_no_sirve(self):
        insertar_cliente(cuit='', dni=0)
        self.assertFalse(tiene_documento({'cuit': '', 'dni': '0'}))

    def test_cuit_compartido_en_mas_de_cinco_no_sirve(self):
        for i in range(MAX_CLIENTES_POR_CUIT + 1):
            insertar_cliente(zona='0', cliente=f'{i:04d}', cuit='20-99999999-9')
        self.assertFalse(tiene_documento({'cuit': '20999999999', 'dni': ''}))

    def test_cuit_compartido_hasta_cinco_si_sirve(self):
        for i in range(MAX_CLIENTES_POR_CUIT):
            insertar_cliente(zona='0', cliente=f'{i:04d}', cuit='20-99999999-9')
        self.assertTrue(tiene_documento({'cuit': '20999999999', 'dni': ''}))

    def test_base_caida_lanza_padron_no_disponible(self):
        with override_settings(ERP_CLIENTES_DB_ALIAS='default'):
            with self.assertRaises(PadronNoDisponible):
                tiene_documento({'cuit': '20123456786', 'dni': ''})
