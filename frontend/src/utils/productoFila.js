// Lógica pura de una fila de producto: estado del botón de pedido y textos de m².
// Sin Vue ni DOM para poder testearla con node:test.

export const TOLERANCIA_CANTIDAD = 0.001

export const ETIQUETAS_BOTON = {
  agregar: 'Agregar',
  actualizar: 'Actualizar',
  en_pedido: 'En el pedido',
}

// Devuelve 'agregar' | 'actualizar' | 'en_pedido' comparando la cantidad elegida
// con la que ya está en el pedido. La comparación tolera diferencias de 0,001
// (redondeos de m² y de cantidades fraccionarias).
export function estadoBoton(cantidad, cantidadEnPedido) {
  if (cantidadEnPedido === null || cantidadEnPedido === undefined || cantidadEnPedido === '') {
    return 'agregar'
  }

  const enPedido = Number(cantidadEnPedido)
  if (!Number.isFinite(enPedido)) return 'agregar'

  const actual = Number(cantidad)
  if (!Number.isFinite(actual)) return 'actualizar'

  return Math.abs(actual - enPedido) <= TOLERANCIA_CANTIDAD ? 'en_pedido' : 'actualizar'
}

const formatoM2 = (valor) => Number(valor).toLocaleString('es-AR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

// "2,20 m² por caja" para artículos que se venden por superficie.
export function textoM2PorCaja(mts2) {
  const n = Number(mts2)
  if (!Number.isFinite(n) || n <= 0) return ''
  return `${formatoM2(n)} m² por caja`
}

// Ayuda debajo del campo de cantidad: "2 cajas de 2,20 m²" (texto corto, sin partirse).
export function textoCajas(cantidad, mts2) {
  const m2 = Number(mts2)
  const cant = Number(cantidad)
  if (!Number.isFinite(m2) || m2 <= 0 || !Number.isFinite(cant) || cant <= 0) return ''
  const cajas = Math.max(1, Math.round(cant / m2))
  return `${cajas} caja${cajas === 1 ? '' : 's'} de ${formatoM2(m2)} m²`
}
