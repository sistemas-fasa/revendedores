// Tests de la lógica pura de la fila de producto. Solo Node: no usa Vue ni DOM.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  ETIQUETAS_BOTON,
  TOLERANCIA_CANTIDAD,
  estadoBoton,
  textoCajas,
  textoM2PorCaja,
} from '../src/utils/productoFila.js'

test('sin producto en el pedido el botón invita a agregar', () => {
  assert.equal(estadoBoton(1, null), 'agregar')
  assert.equal(estadoBoton(1, undefined), 'agregar')
  assert.equal(estadoBoton(1, ''), 'agregar')
  assert.equal(estadoBoton(1, 'no-es-numero'), 'agregar')
  assert.equal(ETIQUETAS_BOTON.agregar, 'Agregar')
})

test('con la misma cantidad en el pedido el botón queda en "En el pedido"', () => {
  assert.equal(estadoBoton(3, 3), 'en_pedido')
  assert.equal(estadoBoton('4.4', 4.4), 'en_pedido')
  assert.equal(ETIQUETAS_BOTON.en_pedido, 'En el pedido')
})

test('la comparación tolera diferencias de hasta 0,001', () => {
  assert.equal(TOLERANCIA_CANTIDAD, 0.001)
  assert.equal(estadoBoton(2.0005, 2), 'en_pedido')
  assert.equal(estadoBoton(2.001, 2), 'en_pedido')
  assert.equal(estadoBoton(2.002, 2), 'actualizar')
  assert.equal(estadoBoton(1, 1.5), 'actualizar')
})

test('si la cantidad cambió el botón pide actualizar', () => {
  assert.equal(estadoBoton(5, 3), 'actualizar')
  assert.equal(estadoBoton(2.2, 4.4), 'actualizar')
  assert.equal(estadoBoton('no-es-numero', 3), 'actualizar')
  assert.equal(ETIQUETAS_BOTON.actualizar, 'Actualizar')
})

test('texto de m² por caja solo para superficies válidas', () => {
  assert.equal(textoM2PorCaja(2.2), '2,20 m² por caja')
  assert.equal(textoM2PorCaja('1.5'), '1,50 m² por caja')
  assert.equal(textoM2PorCaja(0), '')
  assert.equal(textoM2PorCaja(null), '')
  assert.equal(textoM2PorCaja('sin dato'), '')
})

test('la ayuda de cajas cuenta cajas enteras sobre los m² por caja', () => {
  assert.equal(textoCajas(4.4, 2.2), '2 cajas de 2,20 m²')
  assert.equal(textoCajas(2.2, 2.2), '1 caja de 2,20 m²')
  assert.equal(textoCajas(6.6, 2.2), '3 cajas de 2,20 m²')
  assert.equal(textoCajas(0, 2.2), '')
  assert.equal(textoCajas(2.2, 0), '')
})

test('el nombre del producto nunca se recorta (la medida suele ir al final)', async () => {
  const { readFile } = await import('node:fs/promises')
  const source = await readFile(new URL('../src/components/ProductRow.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(source, /line-clamp|text-overflow|\btruncate\b/)
})
