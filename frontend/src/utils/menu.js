// Menú del portal: datos puros de navegación y qué sección está activa.
// Sin Vue ni DOM: se puede probar con Node solo.

export const menuPrincipal = [
  { label: 'Comprar', to: '/productos', seccion: 'comprar' },
  { label: 'Mis pedidos', to: '/pedidos', seccion: 'pedidos' },
  { label: 'Mi cuenta', to: '/comprobantes', seccion: 'cuenta' },
]

// Enlaces de administración (solo staff): primero lo del día a día
// (Pedidos, Clientes, Actividad, Estadísticas), después el resto y al final
// el panel anterior completo.
export const menuAdministracion = [
  { to: '/staff/pedidos', icon: 'fa-receipt', label: 'Pedidos' },
  { to: '/staff/clientes', icon: 'fa-users', label: 'Clientes' },
  { to: '/staff/actividad', icon: 'fa-clock', label: 'Actividad' },
  { to: '/staff/estadisticas', icon: 'fa-chart-bar', label: 'Estadísticas' },
  { to: '/dashboard', icon: 'fa-chart-pie', label: 'Resumen de cuenta' },
  { to: '/staff/destacados', icon: 'fa-star', label: 'Destacados Avenida' },
  { to: '/staff/ocultos', icon: 'fa-eye-slash', label: 'Ocultos en Web' },
  { to: '/staff-carritos', icon: 'fa-shopping-cart', label: 'Carritos de Clientes' },
  { to: '/staff/tracking', icon: 'fa-bullseye', label: 'Tracking' },
  { to: '/bot-test', icon: 'fa-comments', label: 'Bot de Prueba' },
  { to: '/staff/bot-report', icon: 'fa-clipboard-check', label: 'Reporte Bot' },
  { to: '/staff-dashboard', icon: 'fa-chart-line', label: 'Panel anterior' },
]

// '/productos/?oferta=1#lista' → '/productos'. La raíz queda como '/'.
const normalizarPath = (path) => {
  const raw = typeof path === 'string' ? path : ''
  const sinQuery = raw.split(/[?#]/)[0]
  return sinQuery.length > 1 ? sinQuery.replace(/\/+$/, '') : sinQuery
}

// Sección del menú principal que corresponde a una ruta, o null.
export const seccionActiva = (path) => {
  const p = normalizarPath(path)
  if (!p) return null

  if (p === '/productos' || p === '/carrito' || p === '/revisar-pedido') return 'comprar'
  if (p === '/pedidos' || p === '/pedido-confirmado' || p.startsWith('/pedido-confirmado/')) return 'pedidos'
  if (p === '/comprobantes' || p === '/profile') return 'cuenta'
  // Ficha del cliente: /staff/clientes/12 también es Administración.
  if (p === '/staff/clientes' || p.startsWith('/staff/clientes/')) return 'administracion'
  if (p === '/staff/pedidos' || p.startsWith('/staff/pedidos/')) return 'administracion'
  if (menuAdministracion.some((item) => item.to === p)) return 'administracion'
  return null
}

// Etiqueta de filtro con el conteo del menú anterior: "Ofertas 12".
// Sin número cuando el conteo es 0 o no hay dato.
export const etiquetaConConteo = (label, count) => {
  const total = Number(count)
  return Number.isFinite(total) && total > 0 ? `${label} ${total}` : label
}
