// Lógica pura del panel de staff. Solo Node: sin Vue ni DOM.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  ESTADOS_PEDIDO,
  ESTADOS_POR_ATENDER,
  agruparActividadPorDia,
  armarParametrosActividad,
  armarParametrosClientes,
  armarParametrosPedidos,
  correosDePedido,
  diaEnArgentina,
  esPorAtender,
  estadosEnCurso,
  etiquetaDia,
  formatDateTime,
  formatearCantidad,
  hayFalloCorreo,
  nombreClientePedido,
  numeroClientePedido,
  textoCorreo,
  textoEstado,
} from '../src/utils/staff.js'
import { menuAdministracion, seccionActiva } from '../src/utils/menu.js'

test('los estados del pedido son los diez del backend con texto en castellano', () => {
  assert.equal(ESTADOS_PEDIDO.length, 10)
  assert.deepEqual(
    ESTADOS_PEDIDO.map((estado) => estado.value),
    ['PENDIENTE', 'CONFIRMADO', 'REVISADO', 'CARGADO_ERP', 'EN_PROCESO', 'PREPARADO', 'ENVIADO', 'LISTO_RETIRO', 'ENTREGADO', 'CANCELADO']
  )
  assert.equal(textoEstado('PENDIENTE'), 'Pendiente de revisión')
  assert.equal(textoEstado('EN_PROCESO'), 'En preparación')
  assert.equal(textoEstado('RARO'), 'RARO')
  assert.equal(textoEstado(undefined), '')
})

test('por atender son solo pendiente y confirmado', () => {
  assert.deepEqual(ESTADOS_POR_ATENDER, ['PENDIENTE', 'CONFIRMADO'])
  assert.equal(esPorAtender('PENDIENTE'), true)
  assert.equal(esPorAtender('CONFIRMADO'), true)
  assert.equal(esPorAtender('EN_PROCESO'), false)
  assert.equal(esPorAtender('ENTREGADO'), false)
  assert.equal(esPorAtender(undefined), false)
})

test('en curso son todos los demás estados', () => {
  const estados = estadosEnCurso()
  assert.equal(estados.length, 8)
  assert.equal(estados.includes('PENDIENTE'), false)
  assert.equal(estados.includes('CONFIRMADO'), false)
  assert.equal(estados.includes('ENTREGADO'), true)
})

test('armarParametrosPedidos omite vacíos y une varios estados', () => {
  assert.deepEqual(armarParametrosPedidos({}), {})
  assert.deepEqual(
    armarParametrosPedidos({
      estado: ['PENDIENTE', 'CONFIRMADO'],
      buscar: '  ana  ',
      cliente: 12,
      fechaDesde: '2026-03-01',
      fechaHasta: '2026-03-31',
      page: 2,
      pageSize: 20,
    }),
    {
      estado: 'PENDIENTE,CONFIRMADO',
      buscar: 'ana',
      cliente: 12,
      fecha_desde: '2026-03-01',
      fecha_hasta: '2026-03-31',
      page: 2,
      page_size: 20,
    }
  )
  assert.deepEqual(armarParametrosPedidos({ estado: 'ENVIADO', buscar: '   ' }), { estado: 'ENVIADO' })
})

test('armarParametrosActividad y de clientes usan los nombres del backend', () => {
  assert.deepEqual(
    armarParametrosActividad({ tipo: 'visto', desde: '2026-03-01', hasta: '2026-03-02', antesDe: 'cursor', limite: 30 }),
    { tipo: 'visto', desde: '2026-03-01', hasta: '2026-03-02', antes_de: 'cursor', limite: 30 }
  )
  assert.deepEqual(armarParametrosActividad({ tipo: '', antesDe: null }), {})
  assert.deepEqual(armarParametrosClientes({ buscar: ' ana ', activos: true, page: 1, pageSize: 20 }), { buscar: 'ana', activos: '1', page: 1, page_size: 20 })
  assert.deepEqual(armarParametrosClientes({ activos: false }), { activos: '0' })
  assert.deepEqual(armarParametrosClientes({ activos: undefined }), {})
})

test('el día se calcula en hora de Argentina', () => {
  assert.equal(diaEnArgentina('2026-03-11T00:30:00-03:00'), '2026-03-11')
  // 02:30 UTC del 11 es 23:30 del 10 en Argentina.
  assert.equal(diaEnArgentina('2026-03-11T02:30:00Z'), '2026-03-10')
  assert.equal(diaEnArgentina('2026-03-10T15:00:00Z'), '2026-03-10')
  assert.equal(diaEnArgentina('no es fecha'), '')
  assert.equal(diaEnArgentina(null), '')
})

test('etiquetaDia distingue hoy, ayer y la fecha completa', () => {
  assert.equal(etiquetaDia('2026-03-11', '2026-03-11'), 'Hoy')
  assert.equal(etiquetaDia('2026-03-10', '2026-03-11'), 'Ayer')
  assert.equal(etiquetaDia('2026-02-28', '2026-03-01'), 'Ayer')
  assert.equal(etiquetaDia('2026-02-20', '2026-03-01'), '20-02-2026')
})

test('agrupa actividad por día argentino sin reordenar', () => {
  const eventos = [
    { id: 'a', fecha_hora: '2026-03-11T02:30:00Z' }, // 10/03 23:30 AR
    { id: 'b', fecha_hora: '2026-03-10T15:00:00Z' }, // 10/03 12:00 AR
    { id: 'c', fecha_hora: '2026-03-09T15:00:00Z' }, // 09/03 12:00 AR
    { id: 'd', fecha_hora: 'inválida' },
  ]
  const grupos = agruparActividadPorDia(eventos, { hoy: '2026-03-11' })
  assert.deepEqual(grupos.map((grupo) => grupo.dia), ['2026-03-10', '2026-03-09'])
  assert.deepEqual(grupos[0].eventos.map((evento) => evento.id), ['a', 'b'])
  assert.equal(grupos[0].etiqueta, 'Ayer')
  assert.equal(grupos[1].etiqueta, '09-03-2026')
  assert.deepEqual(agruparActividadPorDia([]), [])
})

test('las cantidades van en es-AR sin ceros de más', () => {
  assert.equal(formatearCantidad(2), '2')
  assert.equal(formatearCantidad('2.000'), '2')
  assert.equal(formatearCantidad(2.5), '2,5')
  assert.equal(formatearCantidad(4.32), '4,32')
  assert.equal(formatearCantidad(0), '0')
})

test('fecha y hora de Argentina en 24 horas', () => {
  assert.equal(formatDateTime('2026-12-22T20:06:00Z'), '22-12-2026 17:06')
  assert.equal(formatDateTime('2026-12-22T03:30:00Z'), '22-12-2026 00:30')
  assert.equal(formatDateTime('no es fecha'), '')
  assert.equal(formatDateTime(null), '')
})

test('los correos del pedido muestran estado, error y fallo', () => {
  const pedido = {
    email_cliente_estado: 'ENVIADO',
    email_ventas_estado: 'FALLIDO',
    email_ventas_intentos: 2,
    email_ventas_ultimo_error: 'SMTP caído',
  }
  const correos = correosDePedido(pedido)
  assert.deepEqual(correos.map((correo) => correo.destinatario), ['cliente', 'ventas'])
  assert.equal(correos[0].estado, 'ENVIADO')
  assert.equal(correos[1].error, 'SMTP caído')
  assert.equal(correos[1].intentos, 2)
  assert.equal(hayFalloCorreo(pedido), true)
  assert.equal(hayFalloCorreo({ email_cliente_estado: 'ENVIADO', email_ventas_estado: 'ENVIADO' }), false)
  assert.equal(textoCorreo('FALLIDO'), 'Falló')
  assert.equal(textoCorreo('PENDIENTE'), 'Pendiente')
})

test('nombre y número del cliente salen del snapshot del pedido', () => {
  const pedido = {
    cliente_snapshot: { nombre: 'Ferretería Ana', numero_cliente: '00040' },
    usuario_nombre: 'ana',
  }
  assert.equal(nombreClientePedido(pedido), 'Ferretería Ana')
  assert.equal(numeroClientePedido(pedido), '00040')
  assert.equal(nombreClientePedido({ usuario_nombre: 'ana' }), 'ana')
  assert.equal(numeroClientePedido({}), '')
})

test('Pedidos y Clientes van primeros en Administración', () => {
  assert.equal(menuAdministracion[0].to, '/staff/pedidos')
  assert.equal(menuAdministracion[0].label, 'Pedidos')
  assert.equal(menuAdministracion[1].to, '/staff/clientes')
  assert.equal(menuAdministracion[1].label, 'Clientes')
})

test('seccionActiva reconoce la ficha del cliente y las pantallas nuevas', () => {
  assert.equal(seccionActiva('/staff/clientes'), 'administracion')
  assert.equal(seccionActiva('/staff/clientes/12'), 'administracion')
  assert.equal(seccionActiva('/staff/clientes/12/'), 'administracion')
  assert.equal(seccionActiva('/staff/pedidos'), 'administracion')
  assert.equal(seccionActiva('/staff/pedidos?cliente=3'), 'administracion')
  assert.equal(seccionActiva('/staff'), null)
})
