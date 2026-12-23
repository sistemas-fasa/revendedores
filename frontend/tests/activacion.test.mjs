import test from 'node:test'
import assert from 'node:assert/strict'
import {
  MSG_BLOQUEADO,
  decidir429,
  esYaActiva,
  mensajeEnvio,
  mensajeError,
} from '../src/utils/activacion.js'

test('un 429 de cooldown deja ingresar el código', () => {
  const decision = decidir429(429, { error: 'Ya te enviamos un código.', reintentar_en: 42 })
  assert.equal(decision.irACodigo, true)
  assert.match(decision.mensaje, /Ya te enviamos/)
})

test('un 429 bloqueado o límite general muestra el error', () => {
  const bloqueado = decidir429(429, { error: 'Demasiados intentos.', code: 'bloqueado', reintentar_en: 900 })
  assert.equal(bloqueado.irACodigo, false)
  assert.equal(bloqueado.mensaje, 'Demasiados intentos.')

  const limite = decidir429(429, { detail: 'Request was throttled.' })
  assert.equal(limite.irACodigo, false)
  assert.equal(limite.mensaje, MSG_BLOQUEADO)
})

test('otros errores no cambian de paso', () => {
  const decision = decidir429(400, { error: 'El CUIT o DNI no coincide.' })
  assert.equal(decision.irACodigo, false)
  assert.equal(decision.mensaje, 'El CUIT o DNI no coincide.')
})

test('el límite general del throttle muestra el mensaje en español en cualquier paso', () => {
  // DRF responde 429 con detail en inglés y sin error.
  assert.equal(
    mensajeError(429, { detail: 'Request was throttled. Expected available in 30 seconds.' }),
    MSG_BLOQUEADO,
  )
  // Un 429 con error propio conserva ese mensaje.
  assert.equal(mensajeError(429, { error: 'Podés pedir otro código en 30 segundos.' }),
    'Podés pedir otro código en 30 segundos.')
  // Otros errores usan el error del servidor o el fallback.
  assert.equal(mensajeError(400, { error: 'Datos inválidos.' }, 'Fallback'), 'Datos inválidos.')
  assert.equal(mensajeError(500, {}, 'Fallback'), 'Fallback')
})

test('ya_activa se reconoce en cualquier paso', () => {
  assert.equal(esYaActiva(409, { code: 'ya_activa' }), true)
  assert.equal(esYaActiva(409, { code: 'requiere_ventas' }), false)
  assert.equal(esYaActiva(400, { code: 'ya_activa' }), false)
  assert.equal(esYaActiva(undefined, undefined), false)
})

test('explica por dónde salió el código', () => {
  assert.match(mensajeEnvio({ canales: { email: 'ok', whatsapp: 'omitido' } }), /por email/)
  assert.match(mensajeEnvio({ canales: { email: 'ok', whatsapp: 'ok' } }), /email y WhatsApp/)
})
