import test from 'node:test'
import assert from 'node:assert/strict'
import {
  DIAS_OCULTA, estanOcultas, filasVisibles, ocultarSugerencias, textoCantidad, textoMotivo,
} from '../src/utils/sugerencias.js'

const lista = ['A', 'B', 'C', 'D'].map((clave) => ({ articulo: { clave } }))
const claves = (opciones) => filasVisibles(lista, opciones).map((s) => s.articulo.clave)

test('explica por qué se ofrece y con qué cantidad', () => {
  assert.equal(textoMotivo({ cada_dias: 30, dias_desde: 38 }), 'Lo llevás cada 30 días. La última vez, hace 38 días.')
  assert.equal(textoMotivo({ cada_dias: 7, dias_desde: 1 }), 'Lo llevás cada 7 días. La última vez, hace 1 día.')
  assert.equal(textoMotivo({}), '')
  assert.equal(textoCantidad({ campoa1: '' }, 25), '25')
  assert.equal(textoCantidad({ campoa1: 'A', mts2: '1.44' }, 10.08), '10,08 m²')
})

test('muestra tres y al expandir, todas', () => {
  assert.deepEqual(claves(), ['A', 'B', 'C'])
  assert.deepEqual(claves({ iniciales: 2 }), ['A', 'B'])
  assert.deepEqual(claves({ expandido: true }), ['A', 'B', 'C', 'D'])
})

test('mientras busca ofrece de a una, rota y saltea lo que ya está en el pedido', () => {
  const enPedido = (clave) => clave === 'B'
  assert.deepEqual([0, 1, 2, 3].map((giro) => claves({ compacto: true, giro, enPedido })[0]), ['A', 'C', 'D', 'A'])
  assert.deepEqual(claves({ compacto: true, enPedido: () => true }), [])
})

test('"Ahora no" dura unos días, por usuario y por lugar', () => {
  const datos = new Map()
  const almacen = { getItem: (k) => datos.get(k) ?? null, setItem: (k, v) => datos.set(k, v) }
  ocultarSugerencias(almacen, 1, 'comprar', 0)
  const dia = 86400000
  assert.equal(estanOcultas(almacen, 1, 'comprar', dia), true)
  assert.equal(estanOcultas(almacen, 1, 'comprar', DIAS_OCULTA * dia), false)
  assert.equal(estanOcultas(almacen, 2, 'comprar', dia), false)
  assert.equal(estanOcultas(almacen, 1, 'pedido', dia), false)
})

test('sin almacenamiento no falla', () => {
  const roto = { getItem() { throw new Error() }, setItem() { throw new Error() } }
  ocultarSugerencias(roto, 1, 'comprar')
  assert.equal(estanOcultas(roto, 1, 'comprar'), false)
})
