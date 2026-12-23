// Lógica pura de las Estadísticas del staff. Solo Node: sin Vue ni DOM.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  PERIODOS_ESTADISTICAS,
  altoBarra,
  armarParametrosEstadisticas,
  conPorcentaje,
  etiquetaDiaCorto,
  etiquetaHora,
  etiquetaPeriodo,
  filasDispositivo,
  formatearEntero,
  horasCompletas,
  maximo,
  puntosLinea,
  resumenVentas,
  textoVariacion,
  variacion,
} from '../src/utils/staffEstadisticas.js'

test('los períodos válidos son los que acepta el backend', () => {
  assert.deepEqual(PERIODOS_ESTADISTICAS, [7, 30, 90, 365])
  assert.equal(etiquetaPeriodo(7), 'Últimos 7 días')
  assert.equal(etiquetaPeriodo(365), 'Últimos 365 días')
  assert.equal(etiquetaPeriodo(15), 'Últimos 15 días')
  assert.deepEqual(armarParametrosEstadisticas(30), { dias: 30 })
})

test('maximo y altoBarra arman barras proporcionales', () => {
  assert.equal(maximo([3, 10, 2]), 10)
  assert.equal(maximo([]), 0)
  assert.equal(altoBarra(5, 10), 50)
  assert.equal(altoBarra(10, 10), 100)
  assert.equal(altoBarra(0, 10), 0)
  assert.equal(altoBarra(1, 1000, 2), 2) // mínimo visible
  assert.equal(altoBarra(5, 0), 0)
})

test('puntosLinea reparte la serie a lo ancho del SVG', () => {
  const puntos = puntosLinea([0, 10], { ancho: 120, alto: 60, margen: 10 })
  assert.equal(puntos, '10,50 110,10')
  assert.equal(puntosLinea([], {}), '')
})

test('puntosLinea escala contra el máximo y deja visible lo pequeño', () => {
  // Promedios bajos: el máximo llega arriba y la línea no queda plana abajo.
  const puntos = puntosLinea([0.03, 0.015, 0.03], { ancho: 220, alto: 160, margen: 10 })
  const alturas = puntos.split(' ').map((punto) => Number(punto.split(',')[1]))
  assert.equal(alturas[0], 10) // el máximo usa toda la altura útil
  assert.equal(alturas[0], alturas[2])
  assert.ok(alturas[1] < 150, `el valor mitad debe verse: ${alturas[1]}`)

  // Un valor positivo minúsculo conserva la altura mínima visible.
  assert.equal(puntosLinea([1, 1000], { ancho: 120, alto: 60, margen: 10, minimo: 3 }), '10,47 110,10')
})

test('variacion y textoVariacion comparan con el período anterior', () => {
  assert.equal(variacion(120, 100), 20)
  assert.equal(variacion(80, 100), -20)
  assert.equal(variacion(0, 0), 0)
  assert.equal(variacion(10, 0), null)
  assert.equal(textoVariacion(120, 100), '+20% que el período anterior')
  assert.equal(textoVariacion(80, 100), '-20% que el período anterior')
  assert.equal(textoVariacion(100, 100), 'Igual que el período anterior')
  assert.equal(textoVariacion(10, 0), 'Sin período anterior para comparar')
})

test('resumenVentas calcula totales y promedio diario', () => {
  assert.deepEqual(
    resumenVentas({ dias: 7, totales: { ventas: 70, pedidos: 3 } }),
    { ventas: 70, pedidos: 3, promedio: 10 }
  )
  assert.deepEqual(resumenVentas({}), { ventas: 0, pedidos: 0, promedio: 0 })
})

test('conPorcentaje agrega la participación de cada fila', () => {
  assert.deepEqual(
    conPorcentaje([{ clave: 'a', total: 3 }, { clave: 'b', total: 1 }]).map((f) => f.porcentaje),
    [75, 25]
  )
  assert.deepEqual(conPorcentaje([]), [])
})

test('horasCompletas devuelve las 24 horas en orden', () => {
  const horas = horasCompletas([{ hora: 5, promedio: 1.5 }])
  assert.equal(horas.length, 24)
  assert.equal(horas[5].promedio, 1.5)
  assert.equal(horas[0].promedio, 0)
  assert.equal(etiquetaHora(5), '05:00')
  assert.equal(etiquetaHora(23), '23:00')
})

test('formatearEntero usa separadores de miles', () => {
  assert.equal(formatearEntero(12345), '12.345')
  assert.equal(formatearEntero('x'), '0')
})

test('etiquetaDiaCorto y filasDispositivo preparan los gráficos', () => {
  assert.equal(etiquetaDiaCorto('2026-03-10'), '10/03')
  assert.equal(etiquetaDiaCorto(''), '')
  assert.deepEqual(
    filasDispositivo({ celular: 3, escritorio: 2 }),
    [
      { clave: 'celular', etiqueta: 'Celular', total: 3 },
      { clave: 'escritorio', etiqueta: 'Escritorio', total: 2 },
      { clave: 'otro', etiqueta: 'Sin identificar', total: 0 },
    ]
  )
})
