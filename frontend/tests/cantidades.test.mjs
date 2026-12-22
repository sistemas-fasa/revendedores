// Tests de las reglas de cantidad por caja. Solo Node: no usa Vue ni DOM.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import {
  TOLERANCIA_CAJAS,
  cajasPara,
  esM2,
  normalizarCantidad,
  pasoCantidad,
  pesoItem,
  redondearCantidad,
  restarPaso,
  sumarPaso,
} from '../src/utils/cantidades.js'

const articuloM2 = (mts2) => ({ clave: `A-${mts2}`, campoa1: 'A', mts2, peso: 10 })
const articuloUnidad = (extra = {}) => ({ clave: 'U-1', campoa1: 'C', mts2: 0, peso: 2.5, ...extra })
const mil = (valor) => Math.round(Number(valor) * 1000)

test('reconoce artículos por superficie y su paso', () => {
  assert.equal(esM2(articuloM2(2.3)), true)
  assert.equal(esM2({ campoa1: 'a', mts2: '1.44' }), true)
  assert.equal(esM2({ campoa1: 'C', mts2: 2.3 }), false)
  assert.equal(esM2({ campoa1: 'A', mts2: 0 }), false)
  assert.equal(esM2(null), false)

  assert.equal(pasoCantidad(articuloM2(2.3)), 2.3)
  assert.equal(pasoCantidad(articuloM2(1.44)), 1.44)
  assert.equal(pasoCantidad(articuloUnidad()), 1)
})

test('cajasPara redondea hacia arriba con tolerancia de 1e-6', () => {
  assert.equal(TOLERANCIA_CAJAS, 1e-6)
  // El caso roto: 4,32 / 1,44 da 3.0000000000000004 en coma flotante.
  assert.equal(cajasPara(4.32, 1.44), 3)
  assert.equal(cajasPara(2.88, 1.44), 2)
  assert.equal(cajasPara(2.3, 2.3), 1)
  // Una intermedia siempre sube a la caja siguiente.
  assert.equal(cajasPara(4.7, 2.3), 3)
  assert.equal(cajasPara(4.6, 2.3), 2)
  // Entradas inválidas: mínimo una caja.
  assert.equal(cajasPara(0, 2.3), 1)
  assert.equal(cajasPara(-5, 2.3), 1)
  assert.equal(cajasPara(5, 0), 1)
})

test('normalizarCantidad lleva siempre a un múltiplo exacto de 3 decimales', () => {
  const art = articuloM2(2.3)
  assert.equal(normalizarCantidad(art, 5), 6.9)
  assert.equal(normalizarCantidad(art, 5.9), 6.9)
  assert.equal(normalizarCantidad(art, 6.9), 6.9)
  assert.equal(normalizarCantidad(art, 6.91), 9.2)
  assert.equal(normalizarCantidad(art, ''), 2.3)
  assert.equal(normalizarCantidad(art, 'no-es-numero'), 2.3)
  assert.equal(normalizarCantidad(art, 0), 2.3)
  assert.equal(normalizarCantidad(art, -1), 2.3)

  const unidad = articuloUnidad()
  assert.equal(normalizarCantidad(unidad, 0), 1)
  assert.equal(normalizarCantidad(unidad, 0.2), 1)
  assert.equal(normalizarCantidad(unidad, 2.5), 2.5)
})

test('sumar y restar cuentan cajas enteras, no decimales sueltos', () => {
  const art = articuloM2(2.3)
  let cantidad = 2.3
  for (let cajas = 2; cajas <= 6; cajas += 1) {
    cantidad = sumarPaso(art, cantidad)
    assert.equal(cajasPara(cantidad, 2.3), cajas)
  }
  assert.equal(cantidad, 13.8)
  for (let cajas = 5; cajas >= 1; cajas -= 1) {
    cantidad = restarPaso(art, cantidad)
    assert.equal(cajasPara(cantidad, 2.3), cajas)
  }
  assert.equal(cantidad, 2.3)
  // Nunca baja de una caja.
  assert.equal(restarPaso(art, 2.3), 2.3)

  const unidad = articuloUnidad()
  assert.equal(sumarPaso(unidad, 1), 2)
  assert.equal(restarPaso(unidad, 1), 1)
  assert.equal(restarPaso(unidad, 0.5), 1)
})

test('para cajas de 0,50 a 3,50 m² y 1 a 40 cajas: sumar, restar y escribir dan la caja pedida y el backend la acepta', () => {
  for (let centesimos = 50; centesimos <= 350; centesimos += 1) {
    const caja = centesimos / 100
    const articulo = articuloM2(caja)
    const cajaMil = mil(caja)

    for (let cajas = 1; cajas <= 40; cajas += 1) {
      const esperado = redondearCantidad(cajas * caja)

      // Escribir la cantidad exacta.
      assert.equal(normalizarCantidad(articulo, esperado), esperado, `${caja} m² × ${cajas}`)
      assert.equal(cajasPara(esperado, caja), cajas, `${caja} m² × ${cajas}`)

      // Lo mismo que valida el backend: 3 decimales y múltiplo entero de mts2.
      const cantidadMil = mil(esperado)
      assert.equal(cantidadMil % cajaMil, 0, `${caja} m² × ${cajas}: ${esperado} no es múltiplo`)
      assert.equal(cantidadMil / cajaMil, cajas, `${caja} m² × ${cajas}: cantidad de cajas`)

      // Escribir una intermedia sube a la caja siguiente.
      const intermedia = redondearCantidad(cajas * caja - caja / 2)
      assert.equal(cajasPara(normalizarCantidad(articulo, intermedia), caja), cajas, `${caja} m² intermedia × ${cajas}`)
    }

    // Sumar de a una caja desde la primera hasta la 40.
    let cantidad = caja
    for (let cajas = 2; cajas <= 40; cajas += 1) {
      cantidad = sumarPaso(articulo, cantidad)
      assert.equal(cajasPara(cantidad, caja), cajas, `sumar ${caja} m² hasta ${cajas}`)
      assert.equal(cantidad, redondearCantidad(cajas * caja), `sumar ${caja} m² hasta ${cajas}`)
    }

    // Restar de a una caja desde la 40 hasta la primera.
    for (let cajas = 39; cajas >= 1; cajas -= 1) {
      cantidad = restarPaso(articulo, cantidad)
      assert.equal(cajasPara(cantidad, caja), cajas, `restar ${caja} m² hasta ${cajas}`)
    }
    assert.equal(cantidad, caja)
  }
})

test('casos de producción: 2,30 m² no salta de 5 a 7 cajas y 1,44 m² acepta 4,32', () => {
  const art230 = articuloM2(2.3)
  // Partiendo de una cantidad vieja de 5 m² (3 cajas), sumar lleva a 4 cajas.
  assert.equal(sumarPaso(art230, 5), 9.2)
  assert.equal(cajasPara(sumarPaso(art230, 5), 2.3), 4)
  // La secuencia completa desde una caja no repite ni saltea cajas.
  const secuencia = []
  let cantidad = 2.3
  for (let i = 0; i < 8; i += 1) {
    secuencia.push(cantidad)
    cantidad = sumarPaso(art230, cantidad)
  }
  assert.deepEqual(secuencia, [2.3, 4.6, 6.9, 9.2, 11.5, 13.8, 16.1, 18.4])

  const art144 = articuloM2(1.44)
  assert.equal(normalizarCantidad(art144, 4.32), 4.32)
  assert.equal(cajasPara(4.32, 1.44), 3)
})

test('pesoItem usa el peso por caja en m² y por unidad en el resto', () => {
  assert.equal(pesoItem({ articulo: articuloM2(2.3), cantidad: 4.6 }), 20)
  assert.equal(pesoItem({ articulo: articuloUnidad(), cantidad: 3 }), 7.5)
  assert.equal(pesoItem({ articulo: articuloUnidad({ campoa1: 'A', mts2: 0 }), cantidad: 2 }), 5)
  assert.equal(pesoItem(null), 0)
})

test('fuera de cantidades.js no queda ningún Math.ceil sobre mts2', async () => {
  const raiz = new URL('../src/', import.meta.url)
  const archivos = await readdir(raiz, { recursive: true })
  for (const archivo of archivos) {
    if (!/\.(vue|js)$/.test(archivo) || archivo.endsWith('cantidades.js')) continue
    const fuente = await readFile(new URL(archivo, raiz), 'utf8')
    const coincidencia = fuente.match(/Math\.ceil\s*\([^)]*mts2[^)]*\)/i)
    assert.equal(coincidencia, null, `${archivo} todavía redondea mts2 con Math.ceil: ${coincidencia?.[0] || ''}`)
  }
})
