// Formateo de fechas a dd-mm-aaaa sin corrimientos de día.
//
// `new Date('2026-12-24')` interpreta AAAA-MM-DD como UTC y en Argentina
// (UTC-3) se muestra el día anterior. Por eso AAAA-MM-DD se arma como fecha
// local. Los demás formatos conservan el comportamiento que ya existía:
// AAAA-MM-DDTHH:MM... sigue convirtiéndose a hora local, DD/MM/AAAA se toma
// como fecha local y los timestamps numéricos como milisegundos.

export function formatDate(dateString) {
  if (!dateString) return ''

  try {
    const value = String(dateString).trim()
    let date

    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
      const [year, month, day] = value.split('-').map(Number)
      date = new Date(year, month - 1, day)
      // Un día o mes fuera de rango se desborda a otro mes: se devuelve original.
      if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) {
        return dateString
      }
    }
    // ISO con hora: se conserva la conversión a hora local.
    else if (value.includes('-')) {
      date = new Date(value)
    }
    // DD/MM/AAAA
    else if (value.includes('/')) {
      const parts = value.split('/')
      if (parts.length === 3) {
        date = new Date(parts[2], parts[1] - 1, parts[0])
      }
    }
    // Timestamp en milisegundos
    else if (!isNaN(value)) {
      date = new Date(parseInt(value, 10))
    }
    else {
      date = new Date(value)
    }

    if (!date || isNaN(date.getTime())) {
      return dateString
    }

    const day = date.getDate().toString().padStart(2, '0')
    const month = (date.getMonth() + 1).toString().padStart(2, '0')
    const year = date.getFullYear()

    return `${day}-${month}-${year}`
  } catch (error) {
    console.warn('Error formateando fecha:', dateString, error)
    return dateString
  }
}
