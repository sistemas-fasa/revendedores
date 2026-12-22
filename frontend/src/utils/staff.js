// Lógica pura del panel de staff: pedidos, clientes y actividad.
// Sin Vue ni DOM: se prueba con Node solo.

export const ESTADOS_PEDIDO = [
  { value: 'PENDIENTE', label: 'Pendiente de revisión' },
  { value: 'CONFIRMADO', label: 'Confirmado' },
  { value: 'REVISADO', label: 'Revisado' },
  { value: 'CARGADO_ERP', label: 'Cargado en ERP' },
  { value: 'EN_PROCESO', label: 'En preparación' },
  { value: 'PREPARADO', label: 'Preparado' },
  { value: 'ENVIADO', label: 'Enviado' },
  { value: 'LISTO_RETIRO', label: 'Listo para retirar' },
  { value: 'ENTREGADO', label: 'Entregado' },
  { value: 'CANCELADO', label: 'Cancelado' },
]

// Un pedido "por atender" es el que todavía no empezó a prepararse.
export const ESTADOS_POR_ATENDER = ['PENDIENTE', 'CONFIRMADO']

export const esPorAtender = (estado) => ESTADOS_POR_ATENDER.includes(estado)

export const textoEstado = (estado) =>
  ESTADOS_PEDIDO.find((item) => item.value === estado)?.label || estado || ''

// Estados de la lista "En curso y anteriores": todo lo que ya salió de "Por atender".
export const estadosEnCurso = () =>
  ESTADOS_PEDIDO.map((item) => item.value).filter((estado) => !esPorAtender(estado))

// Clases fijas ya adaptadas al tema (theme.css); nada de hex propios.
export const claseEstado = (estado) => {
  switch (estado) {
    case 'PENDIENTE': return 'border-yellow-200 bg-yellow-100 text-yellow-800'
    case 'CONFIRMADO': return 'border-blue-200 bg-blue-100 text-blue-800'
    case 'EN_PROCESO': return 'border-purple-200 bg-purple-100 text-purple-800'
    case 'PREPARADO': return 'border-gray-200 bg-indigo-100 text-indigo-800'
    case 'ENVIADO': return 'border-orange-200 bg-orange-100 text-orange-800'
    case 'ENTREGADO': return 'border-green-200 bg-green-100 text-green-800'
    case 'CANCELADO': return 'border-red-200 bg-red-100 text-red-800'
    default: return 'border-gray-200 bg-gray-100 text-gray-800'
  }
}

const conValor = (valor) =>
  valor !== undefined && valor !== null && String(valor).trim() !== ''

// Parámetros de GET /api/staff/pedidos/: solo lo que está cargado.
export function armarParametrosPedidos(filtros = {}) {
  const params = {}
  const estado = Array.isArray(filtros.estado) ? filtros.estado.join(',') : filtros.estado
  if (conValor(estado)) params.estado = estado
  if (conValor(filtros.buscar)) params.buscar = String(filtros.buscar).trim()
  if (conValor(filtros.cliente)) params.cliente = filtros.cliente
  if (conValor(filtros.usuario)) params.usuario = filtros.usuario
  if (conValor(filtros.fechaDesde)) params.fecha_desde = filtros.fechaDesde
  if (conValor(filtros.fechaHasta)) params.fecha_hasta = filtros.fechaHasta
  if (conValor(filtros.page)) params.page = filtros.page
  if (conValor(filtros.pageSize)) params.page_size = filtros.pageSize
  return params
}

// Parámetros de GET /api/staff/clientes/<id>/actividad/.
export function armarParametrosActividad(filtros = {}) {
  const params = {}
  if (conValor(filtros.tipo)) params.tipo = filtros.tipo
  if (conValor(filtros.desde)) params.desde = filtros.desde
  if (conValor(filtros.hasta)) params.hasta = filtros.hasta
  if (conValor(filtros.antesDe)) params.antes_de = filtros.antesDe
  if (conValor(filtros.limite)) params.limite = filtros.limite
  return params
}

// Parámetros de GET /api/staff/clientes/.
export function armarParametrosClientes(filtros = {}) {
  const params = {}
  if (conValor(filtros.buscar)) params.buscar = String(filtros.buscar).trim()
  if (filtros.activos === true) params.activos = '1'
  if (filtros.activos === false) params.activos = '0'
  if (conValor(filtros.page)) params.page = filtros.page
  if (conValor(filtros.pageSize)) params.page_size = filtros.pageSize
  return params
}

const ZONA_AR = 'America/Argentina/Buenos_Aires'

const formateadorDia = new Intl.DateTimeFormat('en-CA', {
  timeZone: ZONA_AR,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

// Día calendario en Argentina (AAAA-MM-DD) de una fecha ISO.
export function diaEnArgentina(fecha) {
  if (!fecha) return ''
  const momento = new Date(fecha)
  if (Number.isNaN(momento.getTime())) return ''
  const partes = formateadorDia.formatToParts(momento)
  const valor = (tipo) => partes.find((parte) => parte.type === tipo)?.value || ''
  return `${valor('year')}-${valor('month')}-${valor('day')}`
}

const diaAnterior = (dia) => {
  const [anio, mes, numero] = String(dia).split('-').map(Number)
  if (!anio || !mes || !numero) return ''
  const fecha = new Date(Date.UTC(anio, mes - 1, numero - 1))
  return fecha.toISOString().slice(0, 10)
}

export function etiquetaDia(dia, hoy = diaEnArgentina(new Date())) {
  if (!dia) return ''
  if (dia === hoy) return 'Hoy'
  if (dia === diaAnterior(hoy)) return 'Ayer'
  const [anio, mes, numero] = dia.split('-')
  return `${numero}-${mes}-${anio}`
}

// Agrupa la actividad (ya ordenada) por día de Argentina, sin reordenar.
export function agruparActividadPorDia(eventos = [], { hoy } = {}) {
  const hoyDia = typeof hoy === 'string' && hoy ? hoy : diaEnArgentina(hoy || new Date())
  const grupos = []
  const indice = new Map()
  for (const evento of eventos) {
    const dia = diaEnArgentina(evento?.fecha_hora)
    if (!dia) continue
    if (!indice.has(dia)) {
      indice.set(dia, grupos.length)
      grupos.push({ dia, etiqueta: etiquetaDia(dia, hoyDia), eventos: [] })
    }
    grupos[indice.get(dia)].eventos.push(evento)
  }
  return grupos
}

const formateadorMoneda = new Intl.NumberFormat('es-AR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export const formatearMoneda = (valor) => formateadorMoneda.format(Number(valor) || 0)

const formateadorCantidad = new Intl.NumberFormat('es-AR', {
  maximumFractionDigits: 3,
})

// Cantidad sin ceros de más: 2 -> "2", 2.5 -> "2,5", 4.32 -> "4,32".
export const formatearCantidad = (valor) => formateadorCantidad.format(Number(valor) || 0)

const formateadorFechaHora = new Intl.DateTimeFormat('es-AR', {
  timeZone: ZONA_AR,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

// Fecha y hora de Argentina en 24 horas: "22-12-2026 17:06".
export function formatDateTime(fecha) {
  if (!fecha) return ''
  const momento = new Date(fecha)
  if (Number.isNaN(momento.getTime())) return ''
  const partes = formateadorFechaHora.formatToParts(momento)
  const valor = (tipo) => partes.find((parte) => parte.type === tipo)?.value || ''
  return `${valor('day')}-${valor('month')}-${valor('year')} ${valor('hour')}:${valor('minute')}`
}

// Correos del pedido con su estado persistido, error y fecha de envío.
export function correosDePedido(pedido = {}) {
  return [
    {
      destinatario: 'cliente',
      etiqueta: 'Cliente',
      estado: pedido.email_cliente_estado || 'PENDIENTE',
      intentos: pedido.email_cliente_intentos || 0,
      error: pedido.email_cliente_ultimo_error || '',
      enviadoAt: pedido.email_cliente_enviado_at || null,
    },
    {
      destinatario: 'ventas',
      etiqueta: 'Ventas',
      estado: pedido.email_ventas_estado || 'PENDIENTE',
      intentos: pedido.email_ventas_intentos || 0,
      error: pedido.email_ventas_ultimo_error || '',
      enviadoAt: pedido.email_ventas_enviado_at || null,
    },
  ]
}

export const textoCorreo = (estado) => ({
  PENDIENTE: 'Pendiente',
  ENVIADO: 'Enviado',
  FALLIDO: 'Falló',
}[estado] || estado || 'Pendiente')

export const hayFalloCorreo = (pedido = {}) =>
  correosDePedido(pedido).some((correo) => correo.estado === 'FALLIDO')

export const nombreClientePedido = (pedido = {}) => {
  const snapshot = pedido.cliente_snapshot || {}
  return snapshot.nombre
    || [pedido.first_name, pedido.last_name].filter(Boolean).join(' ')
    || pedido.usuario_nombre
    || ''
}

export const numeroClientePedido = (pedido = {}) =>
  (pedido.cliente_snapshot || {}).numero_cliente || ''
