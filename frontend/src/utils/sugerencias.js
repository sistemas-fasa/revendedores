// Reglas de las sugerencias de compra. Sin Vue ni DOM para poder probarlas con node:test.
import { esM2 } from './cantidades.js'
import { formatDate } from './fechas.js'

export const DIAS_OCULTA = 3
export const FILAS_INICIALES = 3
// En celular, menos: que la lista de productos siga a la vista.
export const FILAS_INICIALES_CELULAR = 2

const DIA_MS = 24 * 60 * 60 * 1000
const formato = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 3 })

const dias = (n) => `${n} ${n === 1 ? 'día' : 'días'}`

// Reposición explica el ciclo; afín, con qué va; oferta, hasta cuándo.
export const textoMotivo = (fila = {}) => {
  if (fila.motivo === 'afin') {
    return fila.porque ? `Va con ${fila.porque}, que ya llevás.` : 'Va con lo que ya llevás.'
  }
  if (fila.motivo === 'oferta') {
    const vence = formatDate(fila.vencimiento_oferta ?? fila.articulo?.vencimiento_oferta)
    return vence ? `En oferta hasta el ${vence}` : 'En oferta'
  }
  const { cada_dias: cada, dias_desde: desde } = fila
  if (!cada || desde === undefined || desde === null) return ''
  return `Lo llevás cada ${dias(cada)}. La última vez, hace ${dias(desde)}.`
}

// El motivo manda al registrar lo agregado: afin y oferta son orígenes propios.
export const origenRegistro = (fila = {}, origen = '') => {
  if (fila.motivo === 'afin') return 'afin'
  if (fila.motivo === 'oferta') return 'oferta'
  return origen
}

export const textoCantidad = (articulo, cantidad) =>
  `${formato.format(Number(cantidad) || 0)}${esM2(articulo) ? ' m²' : ''}`

// Qué filas mostrar. En modo compacto (el cliente está buscando o filtrando)
// se ofrece una sola, que va rotando con cada búsqueda o página.
export const filasVisibles = (sugerencias, { compacto = false, giro = 0, expandido = false, iniciales = FILAS_INICIALES, enPedido = () => false } = {}) => {
  if (compacto) {
    const libres = sugerencias.filter((s) => !enPedido(s.articulo.clave))
    return libres.length ? [libres[giro % libres.length]] : []
  }
  return expandido ? sugerencias : sugerencias.slice(0, iniciales)
}

// "Ahora no": se recuerda por usuario y por lugar durante unos días.
const claveOculta = (usuarioId, origen) => `sugerencias_ocultas_${usuarioId ?? 'anonimo'}_${origen}`

export const ocultarSugerencias = (almacen, usuarioId, origen, ahora = Date.now()) => {
  try { almacen.setItem(claveOculta(usuarioId, origen), String(ahora + DIAS_OCULTA * DIA_MS)) } catch { /* sin almacenamiento */ }
}

export const estanOcultas = (almacen, usuarioId, origen, ahora = Date.now()) => {
  try { return Number(almacen.getItem(claveOculta(usuarioId, origen))) > ahora } catch { return false }
}
