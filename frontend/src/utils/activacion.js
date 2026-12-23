// Lógica pura del wizard de activación de cuenta.

export const MSG_BLOQUEADO =
  'Demasiados intentos. Probá más tarde o comunicate con Ventas.'

// El enlace al ingreso corresponde solo al error de cuenta ya activa.
export function esYaActiva(status, data) {
  return status === 409 && data?.code === 'ya_activa'
}

// Mensaje a mostrar para un error de la API. El límite general del throttle
// llega en inglés, como `detail` y sin `error`: se muestra el texto en español.
export function mensajeError(status, data, fallback = '') {
  if (status === 429) {
    return data?.error || MSG_BLOQUEADO
  }
  return data?.error || fallback
}

// Decide qué hacer ante un 429 de `enviar`. El backend distingue el cooldown
// del envío (trae `reintentar_en`) del número bloqueado o del límite general.
export function decidir429(status, data) {
  if (status !== 429) {
    return { irACodigo: false, mensaje: mensajeError(status, data) }
  }
  const reintentar = Number(data?.reintentar_en)
  if (data?.code === 'bloqueado' || !Number.isFinite(reintentar) || reintentar <= 0) {
    return { irACodigo: false, mensaje: data?.error || MSG_BLOQUEADO }
  }
  return {
    irACodigo: true,
    mensaje: 'Ya te enviamos un código. Ingresalo acá abajo o pedí otro en unos segundos.',
  }
}

export function mensajeEnvio(data) {
  if (data?.canales?.whatsapp === 'omitido') {
    return 'Te enviamos el código por email. Revisá tu casilla (y spam).'
  }
  return 'Te enviamos el código por email y WhatsApp. Revisá ambos.'
}
