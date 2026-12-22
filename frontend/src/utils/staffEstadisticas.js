// Lógica pura de las Estadísticas del staff: geometría de gráficos y textos.
// Sin Vue ni DOM: se prueba con Node solo.

export const PERIODOS_ESTADISTICAS = [7, 30, 90, 365]

export const etiquetaPeriodo = (dias) => ({
  7: 'Últimos 7 días',
  30: 'Últimos 30 días',
  90: 'Últimos 90 días',
  365: 'Últimos 365 días',
}[Number(dias)] || `Últimos ${Number(dias) || 0} días`)

export const armarParametrosEstadisticas = (dias) => ({ dias })

const numero = (valor) => {
  const n = Number(valor)
  return Number.isFinite(n) ? n : 0
}

export const formatearEntero = (valor) =>
  new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 }).format(numero(valor))

export function maximo(valores = []) {
  return valores.reduce((mayor, valor) => Math.max(mayor, numero(valor)), 0)
}

// Altura relativa (0-100) de una barra; el mínimo la deja visible.
export function altoBarra(valor, tope, minimo = 0) {
  const n = Math.max(0, numero(valor))
  const max = numero(tope)
  if (!max) return 0
  return Math.max(minimo, Math.round((n / max) * 100))
}

// Puntos "x,y" de una polilínea SVG para una serie de valores.
// La altura se escala contra el máximo de la serie y, si el valor es mayor que
// cero, se garantiza un mínimo visible para que un gráfico casi plano se vea.
export function puntosLinea(valores = [], { ancho = 600, alto = 160, margen = 10, minimo = 3 } = {}) {
  const tope = maximo(valores)
  const altoUtil = alto - margen * 2
  const paso = valores.length > 1 ? (ancho - margen * 2) / (valores.length - 1) : 0
  return valores.map((valor, indice) => {
    const n = numero(valor)
    const proporcion = tope ? n / tope : 0
    const altura = n > 0 ? Math.max(proporcion * altoUtil, minimo) : 0
    const x = margen + paso * indice
    const y = alto - margen - altura
    return `${Math.round(x * 100) / 100},${Math.round(y * 100) / 100}`
  }).join(' ')
}

// Variación porcentual contra el período anterior; null si no hay base.
export function variacion(actual, anterior) {
  const a = numero(actual)
  const b = numero(anterior)
  if (b === 0) return a === 0 ? 0 : null
  return Math.round(((a - b) / b) * 100)
}

export function textoVariacion(actual, anterior) {
  const valor = variacion(actual, anterior)
  if (valor === null) return 'Sin período anterior para comparar'
  if (valor === 0) return 'Igual que el período anterior'
  return `${valor > 0 ? '+' : ''}${valor}% que el período anterior`
}

// Totales del período y promedio diario de ventas.
export function resumenVentas(estadisticas = {}) {
  const totales = estadisticas.totales || {}
  const dias = Number(estadisticas.dias) || 0
  const ventas = numero(totales.ventas)
  return {
    ventas,
    pedidos: numero(totales.pedidos),
    promedio: dias ? Math.round((ventas / dias) * 100) / 100 : 0,
  }
}

// Ranking con el porcentaje de cada fila sobre el total.
export function conPorcentaje(items = []) {
  const total = items.reduce((suma, item) => suma + numero(item.total), 0)
  return items.map((item) => ({
    ...item,
    porcentaje: total ? Math.round((numero(item.total) / total) * 100) : 0,
  }))
}

// Las 24 horas de la serie, con 0 donde no hubo ingresos.
export function horasCompletas(filas = []) {
  return Array.from({ length: 24 }, (_, hora) => {
    const fila = filas.find((item) => Number(item.hora) === hora)
    return { hora, promedio: fila ? numero(fila.promedio) : 0 }
  })
}

export const etiquetaHora = (hora) => `${String(numero(hora)).padStart(2, '0')}:00`

// "2026-03-10" → "10/03" para los ejes de los gráficos.
export function etiquetaDiaCorto(dia) {
  const partes = String(dia || '').split('-')
  return partes.length === 3 && partes[2] ? `${partes[2]}/${partes[1]}` : ''
}

// Filas del gráfico de dispositivos, siempre en el mismo orden.
export function filasDispositivo(dispositivos = {}) {
  const etiquetas = {
    celular: 'Celular',
    escritorio: 'Escritorio',
    otro: 'Sin identificar',
  }
  return Object.entries(etiquetas).map(([clave, etiqueta]) => ({
    clave,
    etiqueta,
    total: numero(dispositivos[clave]),
  }))
}
