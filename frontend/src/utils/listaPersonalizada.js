// Parámetros de la lista personalizada de "Comprar". Puro, sin Vue ni DOM.
//
// Con "Todos" y sin búsqueda se pide `personalizado=1` y un `corte` ISO con
// zona. En la página 1 el corte es el momento actual; en las siguientes se
// conserva el de la página 1 para que el orden no cambie al paginar. Con
// búsqueda o cualquier filtro activo no se agrega ninguno de los dos.

const valorActivo = (valor) => {
  if (valor === null || valor === undefined || valor === false) return false
  const texto = String(valor).trim().toLowerCase()
  return texto !== '' && texto !== '0' && texto !== 'false' && texto !== 'no'
}

const hayFiltros = (filtros) => {
  if (!filtros) return false
  if (Array.isArray(filtros)) return filtros.some(valorActivo)
  return Object.values(filtros).some(valorActivo)
}

export function parametrosListaPersonalizada({
  pagina = 1,
  busqueda = '',
  filtros = {},
  corteAnterior = null,
  ahora = new Date(),
} = {}) {
  const numeroPagina = Number(pagina) || 1
  const termino = String(busqueda ?? '').trim()

  if (termino || hayFiltros(filtros)) {
    return { params: {}, corte: null }
  }

  const fecha = ahora instanceof Date ? ahora : new Date(ahora)
  const momento = Number.isNaN(fecha.getTime()) ? new Date() : fecha
  const corteActual = momento.toISOString()
  const corte = numeroPagina <= 1
    ? corteActual
    : (corteAnterior ? String(corteAnterior) : corteActual)

  return { params: { personalizado: 1, corte }, corte }
}
