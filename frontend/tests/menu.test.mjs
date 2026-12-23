// Tests de la lógica pura del menú del portal. Solo Node: no usa Vue ni DOM.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  etiquetaConConteo,
  menuAdministracion,
  menuPrincipal,
  seccionActiva,
} from '../src/utils/menu.js'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const leer = (relative) => fs.readFileSync(path.join(root, relative), 'utf8')

test('el menú principal tiene las tres opciones del cliente con sus rutas', () => {
  assert.deepEqual(
    menuPrincipal.map((item) => [item.label, item.to]),
    [
      ['Comprar', '/productos'],
      ['Mis pedidos', '/pedidos'],
      ['Mi cuenta', '/comprobantes'],
    ]
  )
})

test('el menú de administración reúne los enlaces de staff con sus textos', () => {
  assert.equal(menuAdministracion.length, 12)

  const porRuta = new Map(menuAdministracion.map((item) => [item.to, item.label]))
  assert.equal(porRuta.get('/staff/pedidos'), 'Pedidos')
  assert.equal(porRuta.get('/staff/clientes'), 'Clientes')
  assert.equal(porRuta.get('/staff/actividad'), 'Actividad')
  assert.equal(porRuta.get('/staff/estadisticas'), 'Estadísticas')
  assert.equal(porRuta.get('/dashboard'), 'Resumen de cuenta')
  assert.equal(porRuta.get('/staff-dashboard'), 'Panel anterior')
  assert.equal(porRuta.get('/staff/destacados'), 'Destacados Avenida')
  assert.equal(porRuta.get('/staff/ocultos'), 'Ocultos en Web')
  assert.equal(porRuta.get('/staff-carritos'), 'Carritos de Clientes')
  assert.equal(porRuta.get('/staff/tracking'), 'Tracking')
  assert.equal(porRuta.get('/bot-test'), 'Bot de Prueba')
  assert.equal(porRuta.get('/staff/bot-report'), 'Reporte Bot')
})

test('el menú de administración arranca con Pedidos, Clientes, Actividad y Estadísticas y el panel anterior queda último', () => {
  assert.deepEqual(
    menuAdministracion.slice(0, 4).map((item) => item.label),
    ['Pedidos', 'Clientes', 'Actividad', 'Estadísticas']
  )
  assert.equal(menuAdministracion.at(-1).label, 'Panel anterior')
  assert.equal(menuAdministracion.at(-1).to, '/staff-dashboard')
})

test('seccionActiva marca comprar en productos, carrito y revisión', () => {
  for (const path of ['/productos', '/productos?oferta=1', '/productos/?discontinuados=1', '/carrito', '/revisar-pedido']) {
    assert.equal(seccionActiva(path), 'comprar', path)
  }
})

test('seccionActiva marca pedidos, incluida la confirmación con parámetro', () => {
  for (const path of ['/pedidos', '/pedidos/', '/pedido-confirmado', '/pedido-confirmado/40']) {
    assert.equal(seccionActiva(path), 'pedidos', path)
  }
})

test('seccionActiva marca cuenta en comprobantes y perfil', () => {
  for (const path of ['/comprobantes', '/comprobantes/', '/profile']) {
    assert.equal(seccionActiva(path), 'cuenta', path)
  }
})

test('seccionActiva marca administración en todos los enlaces de staff', () => {
  for (const item of menuAdministracion) {
    assert.equal(seccionActiva(item.to), 'administracion', item.to)
  }
})

test('seccionActiva no inventa sección para rutas ajenas al menú', () => {
  for (const path of ['/login', '/', '/staff', '/staff/desconocido', '', null, undefined]) {
    assert.equal(seccionActiva(path), null, String(path))
  }
})

test('los filtros muestran el conteo solo cuando hay artículos', () => {
  assert.equal(etiquetaConConteo('Ofertas', 12), 'Ofertas 12')
  assert.equal(etiquetaConConteo('Discontinuados', 5), 'Discontinuados 5')
  assert.equal(etiquetaConConteo('Ofertas', 0), 'Ofertas')
  assert.equal(etiquetaConConteo('Ofertas', null), 'Ofertas')
})

test('el layout usa la barra superior y ya no monta el menú lateral', () => {
  const layout = leer('src/layouts/MainLayout.vue')
  assert.match(layout, /<Navbar \/>/)
  assert.doesNotMatch(layout, /Sidebar/)
  assert.doesNotMatch(layout, /isSidebarOpen|isMobile|sidebar-mobile-open/)

  assert.equal(fs.existsSync(path.join(root, 'src/components/Sidebar.vue')), false)
  assert.equal(fs.existsSync(path.join(root, 'src/components/SidebarLink.vue')), false)
  assert.equal(fs.existsSync(path.join(root, 'src/assets/sticky-product-search.css')), false)
  assert.doesNotMatch(leer('src/main.js'), /sticky-product-search/)
})

test('la barra superior arma la navegación con el menú y el panel de staff', () => {
  const navbar = leer('src/components/Navbar.vue')
  assert.match(navbar, /aria-label="Principal"/)
  assert.match(navbar, /menuPrincipal/)
  assert.match(navbar, /menuAdministracion/)
  assert.match(navbar, /seccionActiva/)
  assert.match(navbar, /aria-expanded/)
  assert.match(navbar, /aria-controls="admin-menu-panel"/)
  assert.match(navbar, /ChristmasDecor part="logo"/)
})

test('mis datos importa h, no depende del menú lateral y muestra el éxito en verde', () => {
  const source = leer('src/views/UserProfile.vue')
  assert.match(source, /import \{[^}]*\bh\b[^}]*\} from 'vue'/)
  assert.doesNotMatch(source, /md:ml-64/)
  assert.doesNotMatch(source, /isSidebarOpen/)

  const mensaje = source.slice(source.indexOf('v-if="message"'), source.indexOf('v-if="error"'))
  assert.match(mensaje, /bg-green-100/)
  assert.match(mensaje, /text-green-800/)
  assert.doesNotMatch(mensaje, /text-red-700/)
})

test('el panel de administración no se genera para quien no es staff', () => {
  const navbar = leer('src/components/Navbar.vue')
  const panel = navbar.match(/<div[^>]*id="admin-menu-panel"[^>]*>/)
  assert.ok(panel, 'no se encontró el panel de administración')
  assert.match(panel[0], /v-if="isStaff"/)
})

test('mis datos borra la contraseña antes de guardarla en el store', () => {
  const source = leer('src/views/UserProfile.vue')
  const llamada = source.indexOf('updateUserInfo(userData)')
  const borrar = source.indexOf('delete userData.password')
  const guardar = source.indexOf('authStore.user = { ...authStore.user, ...userData }')
  assert.ok(llamada > -1 && borrar > -1 && guardar > -1, 'faltan las líneas esperadas')
  assert.ok(llamada < borrar, 'la contraseña se envía al servidor antes de borrarse')
  assert.ok(borrar < guardar, 'la contraseña no debe llegar al store')
})
