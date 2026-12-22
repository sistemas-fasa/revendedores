// Reglas de cantidad de los artículos del pedido.
//
// Es la ÚNICA implementación de los redondeos por caja: las vistas y los
// componentes deben usar estas funciones en lugar de repetir `Math.ceil`.
// Sin Vue ni DOM para poder probarla con node:test.
//
// En artículos que se venden por superficie (campoa1 'a' con mts2) la cantidad
// es m² y debe ser un múltiplo exacto de los m² por caja, con 3 decimales: es
// lo que valida backend/api/services/cantidades.py.

export const DECIMALES_CANTIDAD = 3

// Tolerancia en cajas: absorbe el error de coma flotante (2,3 × 3 da
// 6.899999… y 4,32 / 1,44 da 3.0000000000000004) sin aceptar una caja de más.
export const TOLERANCIA_CAJAS = 1e-6

const aNumero = (valor) => {
  const numero = Number(valor)
  return Number.isFinite(numero) ? numero : 0
}

// Cantidad con 3 decimales, la precisión que valida el backend.
export const redondearCantidad = (valor) => Number(aNumero(valor).toFixed(DECIMALES_CANTIDAD))

// Artículo que se vende por superficie (m²) y tiene una caja definida.
export const esM2 = (articulo) => {
  if (!articulo) return false
  return String(articulo.campoa1 || '').toLowerCase() === 'a' && aNumero(articulo.mts2) > 0
}

// Paso mínimo de la cantidad: los m² de una caja o 1 unidad.
export const pasoCantidad = (articulo) => {
  if (!esM2(articulo)) return 1
  const paso = redondearCantidad(articulo.mts2)
  return paso > 0 ? paso : 1
}

// Cajas necesarias para cubrir una cantidad, redondeando hacia arriba.
export const cajasPara = (cantidad, caja) => {
  const metros = aNumero(cantidad)
  const porCaja = aNumero(caja)
  if (metros <= 0 || porCaja <= 0) return 1
  return Math.max(1, Math.ceil(metros / porCaja - TOLERANCIA_CAJAS))
}

// Cantidad válida para el artículo: múltiplo exacto de la caja, 3 decimales,
// mínimo un paso. Un valor inválido vuelve al mínimo. En unidades, mínimo 1.
export const normalizarCantidad = (articulo, valor) => {
  const paso = pasoCantidad(articulo)
  const numero = aNumero(valor)
  if (!Number.isFinite(Number(valor)) || numero <= 0) return paso
  if (!esM2(articulo)) return Math.max(1, numero)
  const cajas = cajasPara(numero, paso)
  return redondearCantidad(cajas * paso)
}

// Suma un paso contando cajas enteras (nunca sumando decimales sueltos).
export const sumarPaso = (articulo, cantidad) => {
  if (!esM2(articulo)) return Math.max(1, aNumero(cantidad) + 1)
  const paso = pasoCantidad(articulo)
  const cajas = cajasPara(cantidad, paso)
  return redondearCantidad((cajas + 1) * paso)
}

// Resta un paso contando cajas enteras y nunca baja de una caja.
export const restarPaso = (articulo, cantidad) => {
  if (!esM2(articulo)) return Math.max(1, aNumero(cantidad) - 1)
  const paso = pasoCantidad(articulo)
  const cajas = cajasPara(cantidad, paso)
  return redondearCantidad(Math.max(1, cajas - 1) * paso)
}

// Peso de un ítem del carrito: en m², el peso es por caja; en unidades, por unidad.
export const pesoItem = (item) => {
  if (!item?.articulo) return 0
  const cantidad = aNumero(item.cantidad)
  const peso = aNumero(item.articulo.peso)
  if (esM2(item.articulo)) return (cantidad / pasoCantidad(item.articulo)) * peso
  return cantidad * peso
}
