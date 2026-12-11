/**
 * Temporada navideña del portal.
 *
 * La decoración se enciende sola del 1 de diciembre al 6 de enero inclusive,
 * en la hora local del equipo. Es la única fuente de verdad: el componente
 * recibe una fecha y esta función decide, sin leer el reloj ni guardar estado.
 */

/** Diciembre. `Date#getMonth` cuenta desde cero, así que diciembre es 11. */
const DICIEMBRE = 11

/** Último día de la temporada: el 6 de enero. */
const ULTIMO_DIA_DE_ENERO = 6

/**
 * Devuelve `true` entre el 1 de diciembre y el 6 de enero, ambos incluidos.
 *
 * El 30 de noviembre y el 7 de enero ya son `false`. Con una fecha inválida
 * devuelve `false`, así que un `new Date()` roto apaga la decoración.
 *
 * @param {Date} date fecha a evaluar (normalmente `new Date()`)
 * @returns {boolean}
 */
export function isChristmasSeason(date) {
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) return false
  const mes = date.getMonth()
  if (mes === DICIEMBRE) return true
  return mes === 0 && date.getDate() <= ULTIMO_DIA_DE_ENERO
}
