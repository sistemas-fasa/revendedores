// Tests de la lógica pura de los filtros del catálogo. Solo Node.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {
  FILTROS_CATALOGO,
  esFiltroActivo,
  filtroActivo,
  parametrosCatalogo,
} from '../src/utils/filtrosCatalogo.js'

const leerVista = () => fs.readFileSync(new URL('../src/views/ArticulosView.vue', import.meta.url), 'utf8')

test('los filtros van en el orden de la pantalla con sus enlaces', () => {
  assert.deepEqual(
    FILTROS_CATALOGO.map((filtro) => [filtro.label, filtro.to]),
    [
      ['Todos', '/productos'],
      ['Pedidos antes', '/productos?pedidos_antes=1'],
      ['Favoritos', '/productos?favoritos=1'],
      ['Ofertas', '/productos?oferta=1'],
      ['Discontinuados', '/productos?discontinuados=1'],
    ]
  )
})

test('esFiltroActivo acepta 1, true y s sin importar mayúsculas', () => {
  for (const valor of ['1', 'true', 's', 'S', 'TRUE', ' True ']) {
    assert.equal(esFiltroActivo(valor), true, valor)
  }
  for (const valor of ['0', 'false', 'no', '', null, undefined, 1]) {
    assert.equal(esFiltroActivo(valor), false, String(valor))
  }
  assert.equal(esFiltroActivo(['1', 'x']), true)
})

test('filtroActivo marca Todos cuando no hay filtros en la URL', () => {
  assert.equal(filtroActivo({}), 'todos')
  assert.equal(filtroActivo({ oferta: '0', favoritos: 'false' }), 'todos')
  assert.equal(filtroActivo(undefined), 'todos')
})

test('filtroActivo marca el filtro presente en la URL', () => {
  assert.equal(filtroActivo({ pedidos_antes: '1' }), 'pedidos_antes')
  assert.equal(filtroActivo({ favoritos: 'true' }), 'favoritos')
  assert.equal(filtroActivo({ oferta: 's' }), 'oferta')
  assert.equal(filtroActivo({ discontinuados: '1' }), 'discontinuados')
})

test('con dos filtros a la vez queda activo el primero en el orden de la pantalla', () => {
  assert.equal(filtroActivo({ favoritos: '1', oferta: '1' }), 'favoritos')
  assert.equal(filtroActivo({ oferta: '1', discontinuados: '1' }), 'oferta')
  assert.equal(filtroActivo({ discontinuados: '1', pedidos_antes: '1' }), 'pedidos_antes')
})

test('parametrosCatalogo envía al backend solo los filtros válidos', () => {
  assert.deepEqual(parametrosCatalogo({}), {})
  assert.deepEqual(parametrosCatalogo({ favoritos: 'true' }), { favoritos: 1 })
  assert.deepEqual(parametrosCatalogo({ pedidos_antes: 's', oferta: '1' }), {
    pedidos_antes: 1,
    oferta: 1,
  })
  assert.deepEqual(parametrosCatalogo({ favoritos: '1', discontinuados: '1' }), {
    favoritos: 1,
    discontinuados: 1,
  })
  assert.deepEqual(parametrosCatalogo({ favoritos: '0', oferta: 'no' }), {})
})

test('parametrosCatalogo ignora parámetros que no son de filtros', () => {
  assert.deepEqual(parametrosCatalogo({ buscar: 'MARTILLO', page: '2' }), {})
})

test('la vista recarga una sola vez al cambiar de filtro y vuelve a la página 1', () => {
  const source = leerVista()
  const inicio = source.indexOf('// Un solo watch para los filtros')
  const fin = source.indexOf('// Query `buscar`')
  assert.ok(inicio > -1 && fin > inicio, 'no se encontró el bloque del watch')

  const bloque = source.slice(inicio, fin)
  for (const param of ['pedidos_antes', 'favoritos', 'oferta', 'discontinuados']) {
    assert.match(bloque, new RegExp(`route\\.query\\.${param}`))
  }
  assert.equal((bloque.match(/fetchArticulos\(\)/g) || []).length, 1)
  assert.ok(bloque.indexOf('currentPage.value = 1') < bloque.indexOf('fetchArticulos()'))
})

test('la vista tiene estados vacíos propios para favoritos y pedidos antes', () => {
  const source = leerVista()
  assert.match(source, /Todavía no marcaste favoritos\./)
  assert.match(source, /Tocá el corazón de un producto para guardarlo\./)
  assert.match(source, /Todavía no hiciste pedidos por el portal\./)
  assert.match(source, /Acá vas a ver lo que ya pediste\./)
  assert.match(source, />\s*Ver todos\s*</)
})
