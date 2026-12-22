// Tests de las pantallas de ingreso. Solo Node: lee los archivos reales.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const read = (relative) => fs.readFileSync(path.join(root, relative), 'utf8')
const readCss = (relative) => read(relative).replace(/\/\*[\s\S]*?\*\//g, '')

const blockAfter = (css, selector) => {
  const start = css.indexOf(selector)
  if (start < 0) return ''
  const open = css.indexOf('{', start)
  let depth = 0
  for (let i = open; i < css.length; i += 1) {
    if (css[i] === '{') depth += 1
    if (css[i] === '}') {
      depth -= 1
      if (depth === 0) return css.slice(open + 1, i)
    }
  }
  return ''
}

// --- Tema: ninguna pantalla fuerza el claro ---

test('index.html aplica el tema guardado sin forzar claro en las pantallas de ingreso', () => {
  const html = read('index.html')
  const script = html.slice(html.indexOf('<script>'), html.indexOf('</script>') + 1)
  assert.ok(script.includes("localStorage.getItem('portal_theme')"), 'debe leer la preferencia guardada')
  assert.equal(script.includes('window.location.pathname'), false, 'el script no debe mirar la ruta')
  assert.equal(script.includes("path === '/login'"), false)
  assert.equal(script.includes("indexOf('/recuperar/')"), false)
})

test('App.vue no vuelve a forzar el tema según la ruta', () => {
  const source = read('src/App.vue')
  assert.equal(/applyTheme|readTheme|isAuthPath/.test(source), false)
  assert.equal(source.includes("'light'"), false)
})

// --- Las tres vistas comparten AuthShell y no repiten CSS ---

const VIEWS = ['Login', 'ActivarCuenta', 'RecuperarPassword']

for (const view of VIEWS) {
  test(`${view}.vue usa AuthShell, sin estilos propios ni colores fijos`, () => {
    const source = read(`src/views/${view}.vue`)
    assert.match(source, /<AuthShell\b/)
    assert.match(source, /import AuthShell from '\.\.\/components\/AuthShell\.vue'/)
    assert.equal(source.includes('<style'), false, 'las vistas no deben tener CSS propio')
    assert.equal(/#[0-9a-fA-F]{3,8}\b/.test(source), false, 'las vistas no deben tener hex')
  })
}

test('AuthShell tiene el botón de tema con las dos etiquetas y 44 px', () => {
  const source = read('src/components/AuthShell.vue')
  assert.match(source, /'Usar tema claro'/)
  assert.match(source, /'Usar tema oscuro'/)
  const css = readCss('src/styles/auth.css')
  const block = blockAfter(css, '.auth-page .auth-theme-toggle')
  assert.match(block, /width:\s*44px/)
  assert.match(block, /height:\s*44px/)
})

// --- Contraste de los tokens --auth-* ---

const declarations = (block) => {
  const map = new Map()
  for (const match of block.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) {
    map.set(match[1], match[2].trim())
  }
  return map
}

const resolve = (map, name, seen = new Set()) => {
  if (seen.has(name)) return null
  seen.add(name)
  const raw = map.get(name)
  if (!raw) return null
  const variable = raw.match(/^var\((--[\w-]+)\)$/)
  if (variable) return resolve(map, variable[1], seen)
  return /^#[0-9a-fA-F]{6}$/.test(raw) ? raw : null
}

const luminance = (hex) => {
  const channels = hex
    .replace('#', '')
    .match(/../g)
    .map((part) => parseInt(part, 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
}

const contrast = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const authCss = readCss('src/styles/auth.css')
const lightTokens = declarations(blockAfter(authCss, '.auth-page'))
const darkTokens = declarations(blockAfter(authCss, ':root[data-theme="dark"] .auth-page'))

const assertPairs = (tokens, theme, pairs) => {
  for (const [textToken, backgroundToken] of pairs) {
    const text = resolve(tokens, textToken)
    const background = resolve(tokens, backgroundToken)
    assert.ok(text, `falta ${textToken} en ${theme}`)
    assert.ok(background, `falta ${backgroundToken} en ${theme}`)
    const ratio = contrast(text, background)
    assert.ok(ratio >= 4.5, `${theme}: ${textToken} sobre ${backgroundToken} = ${ratio.toFixed(2)}:1`)
  }
}

const COMMON_PAIRS = [
  ['--auth-page-text', '--auth-page-bg'],
  ['--auth-field-text', '--auth-field-bg'],
  ['--auth-muted', '--auth-page-bg'],
  ['--auth-muted', '--auth-recovery-bg'],
  ['--auth-accent', '--auth-page-bg'],
  ['--auth-label', '--auth-page-bg'],
  ['--auth-link', '--auth-recovery-bg'],
  ['--auth-primary-text', '--auth-primary'],
  ['--auth-primary-text', '--auth-primary-hover'],
  ['--auth-disabled-text', '--auth-disabled-bg'],
  ['--auth-secondary-text', '--auth-secondary-bg'],
  ['--auth-error-text', '--auth-error-bg'],
  ['--auth-success-text', '--auth-success-bg'],
  ['--auth-banner-strong', '--auth-banner-bg'],
  ['--auth-banner-text', '--auth-banner-bg'],
  ['--auth-step-inactive', '--auth-page-bg'],
  ['--auth-step-chip-text', '--auth-step-chip-bg'],
  ['--auth-step-active-chip-text', '--auth-step-active-chip-bg'],
  ['--auth-step-done-chip-text', '--auth-step-done-chip-bg'],
  ['--auth-footer', '--auth-page-bg'],
  ['--auth-brand-text', '--auth-brand-from'],
  ['--auth-brand-text', '--auth-brand-mid'],
  ['--auth-brand-text', '--auth-brand-to'],
]

test('los pares --auth-* superan 4,5:1 en claro', () => {
  assert.ok(lightTokens.size >= 50, `se esperaban los tokens claros, hay ${lightTokens.size}`)
  assertPairs(lightTokens, 'claro', COMMON_PAIRS)
})

test('los pares --auth-* superan 4,5:1 en oscuro', () => {
  const merged = new Map([...lightTokens, ...darkTokens])
  assert.ok(darkTokens.size >= 50, `se esperaban los tokens oscuros, hay ${darkTokens.size}`)
  assertPairs(merged, 'oscuro', [
    ...COMMON_PAIRS,
    ['--auth-brand-muted', '--auth-brand-solid'],
    ['--auth-brand-soft', '--auth-brand-solid'],
    ['--auth-whatsapp-text', '--auth-whatsapp-bg'],
    ['--auth-whatsapp-text', '--auth-whatsapp-hover'],
  ])
})

test('en oscuro el panel de marca es más profundo que en claro', () => {
  const light = resolve(lightTokens, '--auth-brand-from')
  const dark = resolve(new Map([...lightTokens, ...darkTokens]), '--auth-brand-from')
  assert.ok(light && dark)
  assert.ok(luminance(dark) < luminance(light), `oscuro ${dark} debe ser más profundo que claro ${light}`)
})
