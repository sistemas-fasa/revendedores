// Registro de productos abiertos: puro, sin Vue, sin red propia.
// `crearRegistrador` recibe la función de envío y el reloj para poder testearse
// con Node y para que la vista decida cómo enviar (axios, staff, etc.).

export const ESPERA_MS = 30 * 1000

const TIPOS = ['detalle', 'foto']

/**
 * Devuelve `registrar(clave, tipo)`, que avisa como mucho una vez cada 30
 * segundos por par producto + tipo. Nunca lanza errores ni devuelve una
 * promesa que haya que esperar.
 */
export function crearRegistrador({ enviar, ahora = () => Date.now() } = {}) {
  const ultimoEnvio = new Map()

  return function registrar(clave, tipo) {
    try {
      if (typeof enviar !== 'function') return
      if (typeof clave !== 'string' || clave === '') return
      if (!TIPOS.includes(tipo)) return

      const momento = ahora()
      const marca = `${tipo}:${clave}`
      const anterior = ultimoEnvio.get(marca)
      if (anterior !== undefined && momento - anterior < ESPERA_MS) return
      ultimoEnvio.set(marca, momento)

      const resultado = enviar({ clave, tipo })
      if (resultado && typeof resultado.catch === 'function') {
        resultado.catch(() => {})
      }
    } catch (error) {
      // Silencioso a propósito: registrar no debe afectar la pantalla.
    }
  }
}
