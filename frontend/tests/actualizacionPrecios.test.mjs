// Tests del coordinador de actualización de precios. Solo Node: usa promesas
// diferidas para controlar el orden de las respuestas.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  crearActualizadorPrecios,
  firmaCondiciones,
} from '../src/utils/actualizacionPrecios.js'

const condicionesA = { modalidad: 'retira', con_impuestos: true, condicion_pago: '1' }
const condicionesB = { modalidad: 'reparto', con_impuestos: false, condicion_pago: '2' }

const diferido = () => {
  let resolver
  let rechazar
  const promesa = new Promise((resolve, reject) => {
    resolver = resolve
    rechazar = reject
  })
  return { promesa, resolver, rechazar }
}

// Deja correr las continuaciones de las promesas sin depender de tiempos.
const flush = async () => {
  for (let i = 0; i < 20; i += 1) await Promise.resolve()
}

const crearEscenario = () => {
  const llamadas = []
  const pendientes = []
  const estados = []
  const actualizar = (condiciones) => {
    llamadas.push({ ...condiciones })
    const respuesta = diferido()
    pendientes.push(respuesta)
    return respuesta.promesa
  }
  const actualizador = crearActualizadorPrecios({
    actualizar,
    alCambiarEstado: (estado) => estados.push(estado),
  })
  return { llamadas, pendientes, estados, actualizador }
}

test('la firma de condiciones no depende del orden de las claves', () => {
  assert.equal(
    firmaCondiciones({ modalidad: 'retira', con_impuestos: true, condicion_pago: 1 }),
    firmaCondiciones({ condicion_pago: '1', con_impuestos: true, modalidad: 'retira' }),
  )
  assert.notEqual(firmaCondiciones(condicionesA), firmaCondiciones(condicionesB))
})

test('nunca hay dos actualizaciones a la vez y se repite con las últimas condiciones', async () => {
  const { llamadas, pendientes, actualizador } = crearEscenario()
  const espera = actualizador.pedir(condicionesA)
  assert.equal(llamadas.length, 1)

  actualizador.pedir(condicionesB)
  assert.equal(llamadas.length, 1, 'la segunda espera a que termine la primera')

  pendientes[0].resolver()
  await flush()
  assert.equal(llamadas.length, 2)
  assert.deepEqual(llamadas[1], condicionesB, 'se repite con las condiciones nuevas')

  pendientes[1].resolver()
  await espera
  assert.equal(actualizador.estado().actualizando, false)
  assert.equal(actualizador.estado().listo, true)
})

test('una respuesta vieja no queda como definitiva', async () => {
  const { pendientes, actualizador } = crearEscenario()
  const espera = actualizador.pedir(condicionesA)
  actualizador.pedir(condicionesB)

  // Responde A, pero ya no es la condición vigente.
  pendientes[0].resolver()
  await flush()
  assert.equal(actualizador.estado().actualizando, true)
  assert.equal(actualizador.estado().listo, false)

  pendientes[1].resolver()
  await espera
  assert.equal(actualizador.estado().listo, true)
})

test('con error no se puede enviar y se puede reintentar', async () => {
  const { pendientes, actualizador } = crearEscenario()
  const espera = actualizador.pedir(condicionesA)
  pendientes[0].rechazar(new Error('No se pudo actualizar el precio de A-1.'))
  await espera

  assert.equal(actualizador.estado().listo, false)
  assert.equal(actualizador.estado().error.message, 'No se pudo actualizar el precio de A-1.')

  const reintento = actualizador.reintentar()
  pendientes[1].resolver()
  await reintento
  assert.equal(actualizador.estado().listo, true)
  assert.equal(actualizador.estado().error, null)
})

test('el error de una actualización superada por otra no se muestra', async () => {
  const { llamadas, pendientes, actualizador } = crearEscenario()
  const espera = actualizador.pedir(condicionesA)
  actualizador.pedir(condicionesB)

  // Falla A (por ejemplo, se quitó un producto) cuando ya hay otra en cola.
  pendientes[0].rechazar(new Error('El carrito cambió; volvé a actualizar los precios.'))
  await flush()
  assert.equal(actualizador.estado().error, null)
  assert.equal(llamadas.length, 2)

  pendientes[1].resolver()
  await espera
  assert.equal(actualizador.estado().listo, true)
})

test('pedir otra vez mientras corre repite la actualización (por ejemplo al quitar un producto)', async () => {
  const { llamadas, pendientes, actualizador } = crearEscenario()
  const espera = actualizador.pedir(condicionesA)

  // Mismas condiciones, pero el carrito cambió: debe repetirse.
  actualizador.pedir({ ...condicionesA })
  pendientes[0].resolver()
  await flush()
  assert.equal(llamadas.length, 2)
  assert.deepEqual(llamadas[1], condicionesA)

  pendientes[1].resolver()
  await espera
  assert.equal(actualizador.estado().listo, true)
})

test('el estado avisa cada cambio: actualizando, error y listo', async () => {
  const { pendientes, estados, actualizador } = crearEscenario()
  const espera = actualizador.pedir(condicionesA)
  assert.equal(estados.at(-1).actualizando, true)
  assert.equal(estados.at(-1).listo, false)

  pendientes[0].rechazar(new Error('sin precio'))
  await espera
  assert.equal(estados.at(-1).actualizando, false)
  assert.equal(estados.at(-1).listo, false)
  assert.equal(estados.at(-1).error.message, 'sin precio')

  const reintento = actualizador.reintentar()
  pendientes[1].resolver()
  await reintento
  assert.equal(estados.at(-1).listo, true)
})
