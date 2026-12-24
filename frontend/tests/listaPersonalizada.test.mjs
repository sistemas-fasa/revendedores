// Tests de la lógica pura de la lista personalizada de Comprar. Solo Node.
import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { parametrosListaPersonalizada } from '../src/utils/listaPersonalizada.js'
import * as moduloLista from '../src/utils/listaPersonalizada.js'

const AHORA = new Date('2026-12-24T15:30:00.000Z')
const AHORA_ISO = AHORA.toISOString()
const CORTE_ANTERIOR = '2026-12-24T14:00:00.000Z'

test('expone una sola función, sin alias ni export por defecto', () => {
  assert.deepEqual(Object.keys(moduloLista), ['parametrosListaPersonalizada'])
})

test('página 1 con "Todos" y sin búsqueda manda personalizado=1 y el corte actual', () => {
  const resultado = parametrosListaPersonalizada({
    pagina: 1, busqueda: '', filtros: {}, corteAnterior: null, ahora: AHORA,
  })
  assert.deepEqual(resultado, {
    params: { personalizado: 1, corte: AHORA_ISO },
    corte: AHORA_ISO,
  })
})

test('página 1 ignora un corte anterior y toma el momento actual', () => {
  const resultado = parametrosListaPersonalizada({
    pagina: 1, busqueda: '', filtros: {}, corteAnterior: CORTE_ANTERIOR, ahora: AHORA,
  })
  assert.deepEqual(resultado.params, { personalizado: 1, corte: AHORA_ISO })
  assert.equal(resultado.corte, AHORA_ISO)
})

test('página 2 conserva el corte de la página 1', () => {
  const resultado = parametrosListaPersonalizada({
    pagina: 2, busqueda: '', filtros: {}, corteAnterior: CORTE_ANTERIOR, ahora: AHORA,
  })
  assert.deepEqual(resultado, {
    params: { personalizado: 1, corte: CORTE_ANTERIOR },
    corte: CORTE_ANTERIOR,
  })
})

test('con búsqueda no se manda personalizado ni corte', () => {
  const resultado = parametrosListaPersonalizada({
    pagina: 1, busqueda: 'clavo', filtros: {}, corteAnterior: CORTE_ANTERIOR, ahora: AHORA,
  })
  assert.deepEqual(resultado, { params: {}, corte: null })
})

test('con búsqueda en página 2 tampoco se manda nada y se olvida el corte', () => {
  const resultado = parametrosListaPersonalizada({
    pagina: 2, busqueda: '  clavo  ', filtros: {}, corteAnterior: CORTE_ANTERIOR, ahora: AHORA,
  })
  assert.deepEqual(resultado, { params: {}, corte: null })
})

test('con cada filtro activo no se manda personalizado ni corte', () => {
  for (const filtro of ['pedidos_antes', 'favoritos', 'oferta', 'discontinuados']) {
    const resultado = parametrosListaPersonalizada({
      pagina: 1, busqueda: '', filtros: { [filtro]: 1 }, corteAnterior: CORTE_ANTERIOR, ahora: AHORA,
    })
    assert.deepEqual(resultado, { params: {}, corte: null }, filtro)
  }
})

test('filtro en valor inactivo no cuenta como filtro activo', () => {
  const resultado = parametrosListaPersonalizada({
    pagina: 1, busqueda: '', filtros: { oferta: 0, favoritos: '' }, corteAnterior: null, ahora: AHORA,
  })
  assert.deepEqual(resultado.params, { personalizado: 1, corte: AHORA_ISO })
})

test('acepta filtros como lista y búsqueda nula', () => {
  assert.deepEqual(
    parametrosListaPersonalizada({
      pagina: 1, busqueda: null, filtros: ['favoritos'], corteAnterior: null, ahora: AHORA,
    }),
    { params: {}, corte: null },
  )
  assert.deepEqual(
    parametrosListaPersonalizada({
      pagina: 1, busqueda: null, filtros: [], corteAnterior: null, ahora: AHORA,
    }),
    { params: { personalizado: 1, corte: AHORA_ISO }, corte: AHORA_ISO },
  )
})

test('página 2 sin corte anterior usa el momento actual', () => {
  const resultado = parametrosListaPersonalizada({
    pagina: 2, busqueda: '', filtros: {}, corteAnterior: null, ahora: AHORA,
  })
  assert.deepEqual(resultado.params, { personalizado: 1, corte: AHORA_ISO })
})

test('la vista usa la utilidad en fetchArticulos y guarda el corte en una variable del módulo', () => {
  const source = fs.readFileSync(
    new URL('../src/views/ArticulosView.vue', import.meta.url), 'utf8',
  )
  assert.match(source, /import \{ parametrosListaPersonalizada \} from '@\/utils\/listaPersonalizada\.js'/)
  assert.match(source, /let listCorte = null/)
  const inicio = source.indexOf('const fetchArticulos = async () => {')
  const fin = source.indexOf('// === GESTIONAR FAVORITOS ===')
  assert.ok(inicio > -1 && fin > inicio, 'no se encontró fetchArticulos')
  const bloque = source.slice(inicio, fin)
  assert.match(bloque, /parametrosListaPersonalizada\(/)
  assert.match(bloque, /corteAnterior: listCorte/)
  assert.match(bloque, /listCorte = personalizada\.corte/)
  assert.match(bloque, /Object\.assign\(params, personalizada\.params\)/)
  assert.doesNotMatch(bloque, /fetchArticulos\.corte/)
})
