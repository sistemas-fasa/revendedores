// Tests del formateo de fechas. Solo Node: no usa Vue ni DOM.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { formatDate } from '../src/utils/fechas.js'

const TZ = 'America/Argentina/Buenos_Aires'

const conZona = (fn) => {
  const original = process.env.TZ
  process.env.TZ = TZ
  try {
    return fn()
  } finally {
    if (original === undefined) delete process.env.TZ
    else process.env.TZ = original
  }
}

test('AAAA-MM-DD no se corre un día en Argentina', () => {
  conZona(() => {
    // new Date('2026-12-24') sería UTC y en Argentina mostraría el 23.
    assert.equal(formatDate('2026-12-24'), '24-12-2026')
    assert.equal(formatDate('2026-01-01'), '01-01-2026')
    assert.equal(formatDate('2026-03-31'), '31-03-2026')
  })
})

test('AAAA-MM-DDTHH:MM sigue convirtiéndose a hora local', () => {
  conZona(() => {
    assert.equal(formatDate('2026-12-25T02:00:00Z'), '24-12-2026')
    assert.equal(formatDate('2026-12-24T12:30:00'), '24-12-2026')
  })
})

test('conserva los demás formatos aceptados', () => {
  conZona(() => {
    assert.equal(formatDate('24/12/2026'), '24-12-2026')
    assert.equal(formatDate('01/01/2026'), '01-01-2026')

    const timestamp = new Date(2026, 11, 24, 10, 0, 0).getTime()
    assert.equal(formatDate(timestamp), '24-12-2026')
    assert.equal(formatDate(String(timestamp)), '24-12-2026')
  })
})

test('valores vacíos o inválidos se devuelven sin romper', () => {
  conZona(() => {
    assert.equal(formatDate(''), '')
    assert.equal(formatDate(null), '')
    assert.equal(formatDate(undefined), '')
    assert.equal(formatDate('no es fecha'), 'no es fecha')
    assert.equal(formatDate('2026-99-99'), '2026-99-99')
  })
})
