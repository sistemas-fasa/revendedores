// Tests del tema del portal. Solo módulos de Node: no usa Vue ni jsdom.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  THEME_DARK,
  THEME_KEY,
  THEME_LIGHT,
  applyTheme,
  currentTheme,
  normalizeTheme,
  readTheme,
  saveTheme,
  toggleTheme,
} from '../src/utils/theme.js'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

const memoryStorage = (initial = {}) => {
  const data = new Map(Object.entries(initial))
  return {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => data.set(key, String(value)),
    removeItem: (key) => data.delete(key),
    _data: data,
  }
}

const brokenStorage = () => ({
  getItem: () => {
    throw new Error('localStorage bloqueado')
  },
  setItem: () => {
    throw new Error('localStorage bloqueado')
  },
})

test('sin preferencia guardada el tema es oscuro', () => {
  assert.equal(readTheme(memoryStorage()), THEME_DARK)
})

test('una preferencia inválida cae en oscuro', () => {
  assert.equal(readTheme(memoryStorage({ [THEME_KEY]: 'violeta' })), THEME_DARK)
  assert.equal(normalizeTheme('violeta'), THEME_DARK)
})

test('lee la preferencia guardada (dark y light)', () => {
  assert.equal(readTheme(memoryStorage({ [THEME_KEY]: 'light' })), THEME_LIGHT)
  assert.equal(readTheme(memoryStorage({ [THEME_KEY]: 'dark' })), THEME_DARK)
})

test('localStorage que lanza error no rompe la lectura ni la escritura', () => {
  assert.equal(readTheme(brokenStorage()), THEME_DARK)
  assert.equal(saveTheme(THEME_LIGHT, brokenStorage()), THEME_LIGHT)
})

test('alternar y persistir la elección', () => {
  const storage = memoryStorage()
  let theme = readTheme(storage)
  assert.equal(theme, THEME_DARK)

  theme = toggleTheme(theme)
  assert.equal(theme, THEME_LIGHT)
  saveTheme(theme, storage)
  assert.equal(storage.getItem(THEME_KEY), 'light')
  assert.equal(readTheme(storage), THEME_LIGHT)

  theme = toggleTheme(theme)
  assert.equal(theme, THEME_DARK)
  saveTheme(theme, storage)
  assert.equal(readTheme(storage), THEME_DARK)
})

test('aplica data-theme y meta theme-color', () => {
  const meta = {
    attrs: {},
    setAttribute(name, value) {
      this.attrs[name] = value
    },
  }
  const doc = {
    documentElement: { dataset: {} },
    querySelector: (selector) => (selector === 'meta[name="theme-color"]' ? meta : null),
  }

  assert.equal(applyTheme(THEME_LIGHT, doc), THEME_LIGHT)
  assert.equal(doc.documentElement.dataset.theme, 'light')
  assert.equal(meta.attrs.content, '#ffffff')
  assert.equal(currentTheme(doc), THEME_LIGHT)

  applyTheme(THEME_DARK, doc)
  assert.equal(doc.documentElement.dataset.theme, 'dark')
  assert.equal(currentTheme(doc), THEME_DARK)
  assert.equal(meta.attrs.content, '#15171a')
})

test('index.html no carga el CDN de Tailwind', () => {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8')
  assert.equal(html.includes('@tailwindcss/browser'), false)
  assert.equal(html.includes('cdn.jsdelivr.net/npm/@tailwindcss'), false)
})

// --- Contraste de la paleta oscura, leyendo los CSS reales ---

const readCss = (relative) => fs.readFileSync(path.join(root, relative), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')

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

// Valor de una propiedad normal (fill, color, background, border-color).
const property = (block, name) => {
  const match = block.match(new RegExp(`(?:^|[;{\\s])${name}\\s*:\\s*([^;]+);`))
  return match ? match[1].replace(/\s*!important\s*$/, '').trim() : null
}

const resolveValue = (map, value) => {
  if (!value) return null
  const variable = value.match(/^var\((--[\w-]+)\)$/)
  return variable ? resolve(map, variable[1]) : value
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

test('los pares texto/fondo de los tokens oscuros superan 4,5:1', () => {
  const dark = declarations(blockAfter(readCss('src/styles/tokens.css'), ':root[data-theme="dark"]'))
  const pairs = [
    ['--color-text', '--color-bg'],
    ['--color-text', '--color-surface'],
    ['--color-text', '--color-surface-elevated'],
    ['--color-text-muted', '--color-surface'],
    ['--color-text-muted', '--color-bg'],
    ['--color-accent', '--color-surface'],
    ['--color-success', '--color-surface'],
    ['--color-warning', '--color-surface'],
    ['--color-text-on-primary', '--color-primary'],
    ['--color-success-strong', '--color-success-soft'],
    ['--color-warning-strong', '--color-warning-soft'],
    ['--color-danger-strong', '--color-danger-soft'],
  ]

  for (const [textToken, backgroundToken] of pairs) {
    const text = resolve(dark, textToken)
    const background = resolve(dark, backgroundToken)
    assert.ok(text, `falta ${textToken} en el bloque oscuro`)
    assert.ok(background, `falta ${backgroundToken} en el bloque oscuro`)
    const ratio = contrast(text, background)
    assert.ok(ratio >= 4.5, `${textToken} sobre ${backgroundToken}: ${ratio.toFixed(2)}:1`)
  }
})

test('los pares texto/fondo del puente de Tailwind superan 4,5:1 en oscuro', () => {
  const darkTokens = declarations(blockAfter(readCss('src/styles/tokens.css'), ':root[data-theme="dark"]'))
  const darkBridge = declarations(blockAfter(readCss('src/styles/theme.css'), ':root[data-theme="dark"]'))
  // El puente referencia tokens (--color-surface, ...) definidos en tokens.css.
  const dark = new Map([...darkTokens, ...darkBridge])
  const pairs = [
    ['--text-color-gray-950', '--background-color-white'],
    ['--text-color-gray-900', '--background-color-white'],
    ['--text-color-gray-700', '--background-color-gray-50'],
    ['--text-color-gray-500', '--background-color-white'],
    ['--text-color-red-700', '--background-color-white'],
    ['--text-color-red-700', '--background-color-red-50'],
    ['--text-color-green-800', '--background-color-green-50'],
    ['--text-color-amber-950', '--background-color-amber-50'],
    ['--text-color-blue-900', '--background-color-blue-100'],
    ['--text-color-yellow-900', '--background-color-yellow-50'],
    ['--text-color-purple-900', '--background-color-purple-100'],
    ['--text-color-orange-900', '--background-color-orange-100'],
    ['--text-color-indigo-800', '--background-color-indigo-100'],
  ]

  for (const [textToken, backgroundToken] of pairs) {
    const text = resolve(dark, textToken)
    const background = resolve(dark, backgroundToken)
    assert.ok(text, `falta ${textToken} en el bloque oscuro`)
    assert.ok(background, `falta ${backgroundToken} en el bloque oscuro`)
    const ratio = contrast(text, background)
    assert.ok(ratio >= 4.5, `${textToken} sobre ${backgroundToken}: ${ratio.toFixed(2)}:1`)
  }
})

test('todas las --text-color-* oscuras de 500 a 950 se leen sobre la superficie', () => {
  const darkTokens = declarations(blockAfter(readCss('src/styles/tokens.css'), ':root[data-theme="dark"]'))
  const darkBridge = declarations(blockAfter(readCss('src/styles/theme.css'), ':root[data-theme="dark"]'))
  const dark = new Map([...darkTokens, ...darkBridge])
  const surface = resolve(dark, '--background-color-white')
  assert.ok(surface, 'falta --background-color-white en oscuro')

  const scales = [...darkBridge.keys()].filter((name) => /^--text-color-[\w]+-(500|600|700|800|900|950)$/.test(name))
  assert.ok(scales.length >= 20, `se esperaban las escalas de texto, hay ${scales.length}`)

  for (const name of scales) {
    const text = resolve(dark, name)
    assert.ok(text, `falta el valor de ${name}`)
    const ratio = contrast(text, surface)
    assert.ok(ratio >= 4.5, `${name} sobre --background-color-white: ${ratio.toFixed(2)}:1`)
  }
})

test('ApexCharts es legible en oscuro: títulos de eje y menú de descarga', () => {
  const css = readCss('src/styles/theme.css')
  const darkTokens = declarations(blockAfter(readCss('src/styles/tokens.css'), ':root[data-theme="dark"]'))
  const darkBridge = declarations(blockAfter(css, ':root[data-theme="dark"]'))
  const dark = new Map([...darkTokens, ...darkBridge])
  const surface = resolve(dark, '--background-color-white')
  assert.ok(surface)

  const axisBlock = blockAfter(css, ':root[data-theme="dark"] .apexcharts-xaxis-title-text')
  const axisText = resolveValue(dark, property(axisBlock, 'fill'))
  assert.ok(axisText, 'los títulos de eje deben fijar fill')
  assert.ok(contrast(axisText, surface) >= 4.5, `título de eje ${axisText} sobre ${surface}`)

  const menuBlock = blockAfter(css, ':root[data-theme="dark"] .apexcharts-menu')
  const menuText = resolveValue(dark, property(menuBlock, 'color'))
  const menuBackground = resolveValue(dark, property(menuBlock, 'background'))
  assert.ok(menuText, 'el menú debe fijar color')
  assert.ok(menuBackground, 'el menú debe fijar background')
  assert.ok(contrast(menuText, menuBackground) >= 4.5, `menú ${menuText} sobre ${menuBackground}`)

  const itemBlock = blockAfter(css, ':root[data-theme="dark"] .apexcharts-menu-item')
  const itemText = resolveValue(dark, property(itemBlock, 'color'))
  assert.ok(itemText, 'los ítems del menú deben fijar color')
  assert.ok(contrast(itemText, menuBackground) >= 4.5, `ítem ${itemText} sobre ${menuBackground}`)

  const hoverBlock = blockAfter(css, ':root[data-theme="dark"] .apexcharts-menu-item:hover')
  const hoverText = resolveValue(dark, property(hoverBlock, 'color'))
  const hoverBackground = resolveValue(dark, property(hoverBlock, 'background'))
  assert.ok(hoverText, 'el hover del menú debe fijar color')
  assert.ok(hoverBackground, 'el hover del menú debe fijar background')
  assert.ok(contrast(hoverText, hoverBackground) >= 4.5, `hover ${hoverText} sobre ${hoverBackground}`)
})

test('el recuadro de foto de la fila de producto conserva el gris en claro', () => {
  const source = fs.readFileSync(path.join(root, 'src/components/ProductRow.vue'), 'utf8')
  assert.equal((source.match(/product-photo product-photo-tint/g) || []).length, 1)
  const style = source.slice(source.indexOf('<style scoped>'))
  const light = blockAfter(style, '.product-photo-tint')
  assert.match(light, /background-color:\s*var\(--color-gray-100\)/)
  const dark = blockAfter(style, ':root[data-theme="dark"] .product-photo-tint')
  assert.match(dark, /background-color:\s*#fff/)
})

test('"Sin imagen" usa un gris fijo legible sobre el recuadro de foto', () => {
  const source = fs.readFileSync(path.join(root, 'src/components/ProductRow.vue'), 'utf8')
  const labels = [...source.matchAll(/class="([^"]*)"[^>]*>\s*Sin imagen/g)].map((match) => match[1])
  assert.ok(labels.length >= 1, 'se espera el recuadro "Sin imagen" de la fila de producto')

  for (const classes of labels) {
    const fixed = classes.match(/text-\[(#[0-9a-fA-F]{6})\]/)
    assert.ok(fixed, `"Sin imagen" debe usar un gris fijo: ${classes}`)
    for (const background of ['#ffffff', '#f3f4f6']) {
      const ratio = contrast(fixed[1], background)
      assert.ok(ratio >= 4.5, `"Sin imagen" ${fixed[1]} sobre ${background}: ${ratio.toFixed(2)}:1`)
    }
  }
})

test('el rojo sólido del oscuro usa el rojo del tema', () => {
  const darkTokens = declarations(blockAfter(readCss('src/styles/tokens.css'), ':root[data-theme="dark"]'))
  const darkBridge = declarations(blockAfter(readCss('src/styles/theme.css'), ':root[data-theme="dark"]'))
  const dark = new Map([...darkTokens, ...darkBridge])
  const primary = resolve(dark, '--color-primary')
  assert.ok(primary)
  assert.equal(resolve(dark, '--background-color-red-600'), primary)
  assert.equal(resolve(dark, '--background-color-red-700'), primary)
  assert.equal(resolve(dark, '--background-color-red-800'), '#b81827')
})

test('en oscuro el borde por defecto usa el color de borde del tema', () => {
  const base = blockAfter(readCss('src/styles/theme.css'), '@layer base')
  assert.match(base, /data-theme="dark"/)
  assert.match(base, /border-color:\s*var\(--color-border\)/)
})
