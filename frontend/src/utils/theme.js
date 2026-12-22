// Tema del portal: preferencia guardada, aplicación y alternancia.
// Las funciones son puras respecto de Vue (se pueden probar con Node solo).

export const THEME_KEY = 'portal_theme'
export const THEME_DARK = 'dark'
export const THEME_LIGHT = 'light'

// Color de la barra del navegador/PWA para cada tema.
export const THEME_COLORS = {
  [THEME_DARK]: '#15171a',
  [THEME_LIGHT]: '#ffffff',
}

const getStorage = () => {
  try {
    return globalThis.localStorage ?? null
  } catch {
    // En algunos navegadores con almacenamiento bloqueado, hasta el acceso lanza.
    return null
  }
}

export const normalizeTheme = (value) => (value === THEME_LIGHT ? THEME_LIGHT : THEME_DARK)

export const toggleTheme = (theme) =>
  normalizeTheme(theme) === THEME_DARK ? THEME_LIGHT : THEME_DARK

// Ausente, inválida o con localStorage bloqueado: oscuro.
export const readTheme = (storage = getStorage()) => {
  try {
    return normalizeTheme(storage?.getItem(THEME_KEY))
  } catch {
    return THEME_DARK
  }
}

export const saveTheme = (theme, storage = getStorage()) => {
  const value = normalizeTheme(theme)
  try {
    storage?.setItem(THEME_KEY, value)
  } catch {
    // Sin almacenamiento: el tema se aplica igual para esta sesión.
  }
  return value
}

export const applyTheme = (theme, doc = globalThis.document) => {
  const value = normalizeTheme(theme)
  try {
    if (doc?.documentElement) {
      doc.documentElement.dataset.theme = value
    }
    const meta = doc?.querySelector?.('meta[name="theme-color"]')
    if (meta?.setAttribute) {
      meta.setAttribute('content', THEME_COLORS[value])
    }
  } catch {
    // Sin documento (tests o SSR): no hay nada que aplicar.
  }
  return value
}

// Tema efectivamente pintado ahora mismo.
export const currentTheme = (doc = globalThis.document) =>
  normalizeTheme(doc?.documentElement?.dataset?.theme)
