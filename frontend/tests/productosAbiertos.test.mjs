// Tests de la lógica pura del registro de productos abiertos. Solo Node.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { ESPERA_MS, crearRegistrador } from '../src/utils/productosAbiertos.js'

function entorno(inicio = 0) {
  const envios = []
  let reloj = inicio
  const registrar = crearRegistrador({
    enviar: (dato) => { envios.push(dato) },
    ahora: () => reloj,
  })
  return {
    envios,
    registrar,
    avanzar: (ms) => { reloj += ms },
  }
}

test('envía una vez al abrir un producto', () => {
  const { envios, registrar } = entorno()
  registrar('0300106', 'detalle')
  assert.deepEqual(envios, [{ clave: '0300106', tipo: 'detalle' }])
})

test('no repite el mismo producto y tipo dentro de 30 segundos', () => {
  const { envios, registrar, avanzar } = entorno()
  registrar('0300106', 'detalle')
  avanzar(ESPERA_MS - 1)
  registrar('0300106', 'detalle')
  assert.equal(envios.length, 1)
  avanzar(1)
  registrar('0300106', 'detalle')
  assert.equal(envios.length, 2)
})

test('detalle y foto se cuentan por separado para el mismo producto', () => {
  const { envios, registrar } = entorno()
  registrar('0300106', 'detalle')
  registrar('0300106', 'foto')
  registrar('0300106', 'detalle')
  assert.deepEqual(envios.map((e) => e.tipo), ['detalle', 'foto'])
})

test('productos distintos se envían aunque sean seguidos', () => {
  const { envios, registrar, avanzar } = entorno()
  for (const clave of ['A.1', 'B 2', 'c3', 'D4', 'E5']) {
    registrar(clave, 'detalle')
    avanzar(10)
  }
  assert.equal(envios.length, 5)
})

test('claves con puntos, espacios o mayúsculas se distinguen entre sí', () => {
  const { envios, registrar } = entorno()
  registrar('abc', 'foto')
  registrar('ABC', 'foto')
  registrar('a.bc', 'foto')
  registrar('ab c', 'foto')
  assert.deepEqual(envios.map((e) => e.clave), ['abc', 'ABC', 'a.bc', 'ab c'])
})

test('abrir, cerrar y volver a abrir enseguida envía una sola vez', () => {
  const { envios, registrar, avanzar } = entorno()
  registrar('0300106', 'detalle') // abrir
  avanzar(2000)
  registrar('0300106', 'detalle') // cerrar y volver a abrir
  avanzar(2000)
  registrar('0300106', 'detalle')
  assert.equal(envios.length, 1)
})

test('un error de envío es silencioso y no devuelve nada que esperar', () => {
  let llamadas = 0
  const registrar = crearRegistrador({
    enviar: () => {
      llamadas += 1
      throw new Error('sin red')
    },
    ahora: () => 0,
  })
  assert.equal(registrar('0300106', 'detalle'), undefined)
  assert.equal(llamadas, 1)
})

test('una promesa rechazada del envío no queda sin atrapar', async () => {
  const rechazos = []
  const alRechazar = (motivo) => rechazos.push(motivo)
  process.on('unhandledRejection', alRechazar)
  try {
    const registrar = crearRegistrador({
      enviar: () => Promise.reject(new Error('401')),
      ahora: () => 0,
    })
    assert.equal(registrar('0300106', 'foto'), undefined)
    await new Promise((resolve) => setTimeout(resolve, 0))
    assert.deepEqual(rechazos, [])
  } finally {
    process.off('unhandledRejection', alRechazar)
  }
})

test('ignora claves o tipos inválidos sin llamar al envío', () => {
  const { envios, registrar } = entorno()
  registrar('', 'detalle')
  registrar(null, 'detalle')
  registrar(123, 'detalle')
  registrar('0300106', 'otro')
  registrar('0300106')
  assert.deepEqual(envios, [])
})

test('la fila emite open-detail solo al desplegar, no al cerrar', () => {
  const source = fs.readFileSync(new URL('../src/components/ProductRow.vue', import.meta.url), 'utf8')
  assert.match(source, /@click="alternarDetalle"/)
  assert.doesNotMatch(source, /@click="expandido = !expandido"/)
  const bloque = source.slice(source.indexOf('function alternarDetalle'))
  assert.match(bloque, /expandido\.value = !expandido\.value/)
  assert.match(bloque, /if \(expandido\.value\) emit\('open-detail'\)/)
})
