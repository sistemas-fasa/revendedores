// Filtros del catálogo de productos: cuál está activo en pantalla y qué
// parámetros se le mandan al backend. Sin Vue ni DOM: se prueba con Node solo.

export const FILTROS_CATALOGO = [
  { id: 'todos', label: 'Todos', to: '/productos' },
  { id: 'pedidos_antes', label: 'Pedidos antes', to: '/productos?pedidos_antes=1', param: 'pedidos_antes' },
  { id: 'favoritos', label: 'Favoritos', to: '/productos?favoritos=1', param: 'favoritos' },
  { id: 'oferta', label: 'Ofertas', to: '/productos?oferta=1', param: 'oferta' },
  { id: 'discontinuados', label: 'Discontinuados', to: '/productos?discontinuados=1', param: 'discontinuados' },
]

// Mismos valores que acepta el backend para `oferta` y compañía.
const VALORES_ACTIVOS = ['1', 'true', 's']

export const esFiltroActivo = (valor) => {
  const primero = Array.isArray(valor) ? valor[0] : valor
  if (typeof primero !== 'string') return false
  return VALORES_ACTIVOS.includes(primero.trim().toLowerCase())
}

// Id del primer filtro activo según el orden de la pantalla; 'todos' si ninguno.
export const filtroActivo = (query) => {
  const q = query || {}
  const encontrado = FILTROS_CATALOGO.find(
    (filtro) => filtro.param && esFiltroActivo(q[filtro.param])
  )
  return encontrado ? encontrado.id : 'todos'
}

// Parámetros que entiende el backend: combina todos los filtros de la URL.
export const parametrosCatalogo = (query) => {
  const q = query || {}
  const params = {}
  for (const filtro of FILTROS_CATALOGO) {
    if (filtro.param && esFiltroActivo(q[filtro.param])) {
      params[filtro.param] = 1
    }
  }
  return params
}
