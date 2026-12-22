// Coordina la actualización de precios del pedido antes de enviarlo.
//
// Reglas:
// - Nunca hay dos actualizaciones a la vez.
// - Si las condiciones cambian mientras corre una, al terminar se ejecuta otra
//   con las últimas condiciones.
// - Una respuesta vieja no queda como definitiva: solo la última corrida, con
//   las condiciones vigentes, habilita el envío.
//
// Es pura (sin Vue ni DOM): recibe la función que actualiza y avisa el estado
// por callback, así se puede probar con node:test.

// Firma estable de las condiciones que cambian los precios (el orden de las
// claves no importa y un número y su texto valen lo mismo).
export const firmaCondiciones = (condiciones = {}) => JSON.stringify({
  modalidad: String(condiciones.modalidad ?? ''),
  con_impuestos: String(condiciones.con_impuestos ?? ''),
  condicion_pago: String(condiciones.condicion_pago ?? ''),
})

export function crearActualizadorPrecios({ actualizar, alCambiarEstado = () => {} }) {
  if (typeof actualizar !== 'function') throw new TypeError('actualizar debe ser una función')

  let condiciones = null
  let corriendo = false
  let pendiente = false
  let firmaAplicada = null
  let error = null
  let espera = null
  let resolverEspera = null

  const firmaActual = () => firmaCondiciones(condiciones)

  // Estado que consume la pantalla. `listo` solo es true si la última
  // actualización correcta corresponde a las condiciones actuales.
  const estado = () => ({
    actualizando: corriendo,
    listo: !corriendo && !error && firmaAplicada !== null && firmaAplicada === firmaActual(),
    error,
  })

  const publicar = () => alCambiarEstado(estado())

  const abrirEspera = () => {
    if (!espera) espera = new Promise((resolve) => { resolverEspera = resolve })
    return espera
  }

  const cerrarEspera = () => {
    const resolver = resolverEspera
    espera = null
    resolverEspera = null
    resolver?.()
  }

  const ejecutar = async () => {
    if (corriendo || !condiciones) return
    corriendo = true
    pendiente = false
    error = null
    const firmaObjetivo = firmaActual()
    const instantanea = { ...condiciones }
    publicar()
    try {
      await actualizar(instantanea)
      // Si mientras tanto cambiaron las condiciones, esta respuesta ya no vale.
      if (firmaObjetivo === firmaActual()) firmaAplicada = firmaObjetivo
    } catch (excepcion) {
      // Si ya hay otro pedido en cola, el error del anterior no se muestra:
      // se repite con las condiciones nuevas (por ejemplo al quitar un producto).
      if (!pendiente && firmaObjetivo === firmaActual()) error = excepcion
    } finally {
      corriendo = false
      if (pendiente) {
        ejecutar()
      } else {
        publicar()
        cerrarEspera()
      }
    }
  }

  return {
    // Pide precios para las condiciones dadas. Devuelve una promesa que se
    // resuelve cuando no queda ninguna actualización pendiente.
    pedir(nuevasCondiciones) {
      condiciones = { ...nuevasCondiciones }
      error = null
      const esperaPedido = abrirEspera()
      if (!corriendo) {
        ejecutar()
      } else {
        // Aunque las condiciones no cambien hay que repetir: quien pide pudo
        // haber cambiado el carrito (por ejemplo, al quitar un producto).
        pendiente = true
        publicar()
      }
      return esperaPedido
    },

    // Vuelve a intentar después de un error.
    reintentar() {
      if (!condiciones) return Promise.resolve()
      error = null
      const esperaPedido = abrirEspera()
      if (!corriendo) ejecutar()
      else {
        pendiente = true
        publicar()
      }
      return esperaPedido
    },

    estado,
  }
}
