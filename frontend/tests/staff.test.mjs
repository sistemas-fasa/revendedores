// Lógica pura del panel de staff. Solo Node: sin Vue ni DOM.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  ESTADOS_PEDIDO,
  ESTADOS_POR_ATENDER,
  MAXIMO_GUIA,
  MAXIMO_REACTIVACION,
  agregarASeleccion,
  agruparActividadPorDia,
  armarCuerpoEnvio,
  armarParametrosActividad,
  armarParametrosActividadGeneral,
  armarParametrosClientes,
  armarParametrosInactivos,
  armarParametrosPedidos,
  armarParametrosResumenActividad,
  correosDePedido,
  diaEnArgentina,
  esPorAtender,
  estadosEnCurso,
  etiquetaDia,
  formatDateTime,
  formatHora,
  formatearCantidad,
  hayFalloCorreo,
  motivoNoElegible,
  motivoNoElegibleGuia,
  nombreClientePedido,
  numeroClientePedido,
  puedeRecibirCorreo,
  puedeRecibirGuia,
  textoCantidadNotas,
  textoResumen,
  textoCorreo,
  textoEstado,
  validarNota,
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

test('formatHora muestra la hora de Argentina en 24 horas', () => {
  assert.equal(formatHora('2026-12-22T20:06:00Z'), '17:06')
  assert.equal(formatHora('2026-12-23T02:59:00Z'), '23:59')
  assert.equal(formatHora(''), '')
  assert.equal(formatHora('no es fecha'), '')
})

test('validarNota recorta, exige texto y respeta los 1000 caracteres', () => {
  assert.deepEqual(validarNota('  Hola  '), { valida: true, texto: 'Hola', error: '' })
  assert.equal(validarNota('   ').valida, false)
  assert.equal(validarNota(undefined).valida, false)
  assert.equal(validarNota('a'.repeat(1000)).valida, true)
  const largo = validarNota('a'.repeat(1001))
  assert.equal(largo.valida, false)
  assert.match(largo.error, /1000/)
})

test('textoCantidadNotas singular, plural y vacío', () => {
  assert.equal(textoCantidadNotas(0), '')
  assert.equal(textoCantidadNotas(null), '')
  assert.equal(textoCantidadNotas(1), '1 nota')
  assert.equal(textoCantidadNotas(2), '2 notas')
})

test('armarParametrosActividadGeneral suma cliente e incluir_staff', () => {
  assert.deepEqual(
    armarParametrosActividadGeneral({ tipo: 'ingreso', desde: '2026-03-10', cliente: 5, incluirStaff: true, limite: 30 }),
    { tipo: 'ingreso', desde: '2026-03-10', cliente: 5, incluir_staff: '1', limite: 30 }
  )
  assert.deepEqual(armarParametrosActividadGeneral({}), {})
  assert.deepEqual(armarParametrosResumenActividad({ dia: '2026-03-10' }), { dia: '2026-03-10' })
  assert.deepEqual(armarParametrosResumenActividad({}), {})
})

test('armarParametrosInactivos arma los filtros de la pantalla', () => {
  assert.deepEqual(
    armarParametrosInactivos({ dias: 60, search: ' ana ', soloConEmail: true, page: 2, pageSize: 20 }),
    { dias: 60, search: 'ana', solo_con_email: '1', page: 2, page_size: 20 }
  )
  assert.deepEqual(armarParametrosInactivos({ soloConEmail: false }), { solo_con_email: '0' })
})

test('solo se puede invitar a quien tiene email y no pidió la baja', () => {
  assert.equal(puedeRecibirCorreo({ email: 'a@b.com' }), true)
  assert.equal(puedeRecibirCorreo({ email: 'a@b.com', recibe_ofertas_email: false }), false)
  assert.equal(puedeRecibirCorreo({ email: '' }), false)
  assert.equal(motivoNoElegible({ email: '' }), 'Sin email')
  assert.equal(motivoNoElegible({ email: 'a@b.com', recibe_ofertas_email: false }), 'Pidió la baja')
  assert.equal(motivoNoElegible({ email: 'a@b.com' }), '')
})

test('la guía de vuelta solo se puede enviar a quien volvió', () => {
  assert.equal(puedeRecibirGuia({ cliente_id: 1, volvio: true, email: 'a@b.com' }), true)
  assert.equal(puedeRecibirGuia({ cliente_id: 1, volvio: false, email: 'a@b.com' }), false)
  assert.equal(puedeRecibirGuia({ cliente_id: 1, email: 'a@b.com' }), false)
  assert.equal(motivoNoElegibleGuia({ cliente_id: 1, volvio: false, email: 'a@b.com' }), 'Todavía no volvió')
  assert.equal(motivoNoElegibleGuia({ volvio: true, email: 'a@b.com' }), 'Sin cliente')
  assert.equal(motivoNoElegibleGuia({ cliente_id: 1, volvio: true, email: '' }), 'Sin email')
  assert.equal(
    motivoNoElegibleGuia({ cliente_id: 1, volvio: true, email: 'a@b.com', recibe_ofertas_email: false }),
    'Pidió la baja'
  )
  assert.equal(motivoNoElegibleGuia({ cliente_id: 1, volvio: true, email: 'a@b.com' }), '')
})

test('agregarASeleccion respeta el máximo y cuenta los que no entraron', () => {
  const parcial = agregarASeleccion(new Set([1]), [1, 2, 3], 2)
  assert.deepEqual([...parcial.seleccion], [1, 2])
  assert.equal(parcial.agregados, 1)
  assert.equal(parcial.bloqueados, 1)

  const lleno = agregarASeleccion(new Set([1, 2]), [2, 3, 4], 2)
  assert.deepEqual([...lleno.seleccion], [1, 2])
  assert.equal(lleno.agregados, 0)
  assert.equal(lleno.bloqueados, 2)

  const max200 = agregarASeleccion(new Set(), Array.from({ length: 201 }, (_, indice) => indice + 1), MAXIMO_REACTIVACION)
  assert.equal(max200.seleccion.size, 200)
  assert.equal(max200.bloqueados, 1)
  assert.equal(MAXIMO_REACTIVACION, 200)
  assert.equal(MAXIMO_GUIA, 100)
})

test('textoResumen muestra "—" sin dato y el número cuando llegó', () => {
  assert.equal(textoResumen(null), '—')
  assert.equal(textoResumen(undefined), '—')
  assert.equal(textoResumen(0), '0')
  assert.equal(textoResumen(12), '12')
})

test('armarCuerpoEnvio copia los ids y agrega días si vienen', () => {
  const ids = [1, 2]
  const cuerpo = armarCuerpoEnvio(ids, 30)
  assert.deepEqual(cuerpo, { cliente_ids: [1, 2], dias: 30 })
  ids.push(3)
  assert.deepEqual(cuerpo.cliente_ids, [1, 2])
  assert.deepEqual(armarCuerpoEnvio([5]), { cliente_ids: [5] })
})
