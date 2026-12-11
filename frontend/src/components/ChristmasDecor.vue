<script setup>
import { computed } from 'vue'
import { isChristmasSeason } from '@/seasonal/christmas'

/**
 * Decoración navideña del portal autenticado.
 *
 * Es sólo presentación: no toca branding, permisos ni datos, y no guarda
 * estado (la temporada la decide `isChristmasSeason`). `date` existe para
 * fijar la fecha en pruebas; en la app se usa la fecha del equipo.
 *
 * Las tres piezas viven en lugares distintos del shell, así que el componente
 * se monta por partes con `part`:
 * - `logo`:   dentro de `.portal-brand-logo`, sobre la esquina del título;
 * - `topbar`: al final del `Navbar`, pegado al borde inferior;
 * - `snow`:   al final de `MainLayout`, como capa fija sobre el contenido.
 * Sin `part` (valor `all`) dibuja las tres.
 */

const props = defineProps({
  date: { type: Date, default: undefined },
  part: { type: String, default: 'all', validator: (v) => ['all', 'logo', 'topbar', 'snow'].includes(v) },
})

const enTemporada = computed(() => isChristmasSeason(props.date ?? new Date()))
const muestraLogo = computed(() => enTemporada.value && (props.part === 'all' || props.part === 'logo'))
const muestraTopbar = computed(() => enTemporada.value && (props.part === 'all' || props.part === 'topbar'))
const muestraNieve = computed(() => enTemporada.value && (props.part === 'all' || props.part === 'snow'))

// Guirnalda: los cuatro colores se repiten a lo largo de la tira y cada
// foquito titila con un desfasaje distinto para que no parpadeen en bloque.
const COLORES = ['rojo', 'verde', 'dorado', 'azul']
const LUCES = Array.from({ length: 26 }, (_, indice) => ({
  id: indice,
  color: COLORES[indice % COLORES.length],
  izquierda: `${(((indice + 0.5) * 100) / 26).toFixed(3)}%`,
  retardo: `${((indice % 7) * 0.35).toFixed(2)}s`,
}))

// Nieve: 24 copos (el máximo acordado es 30). Posiciones, tamaños y tiempos
// salen de una serie fija, no de Math.random: el dibujo es el mismo en cada
// render y se puede revisar en una captura.
const COPOS = 24
const copos = Array.from({ length: COPOS }, (_, indice) => {
  const paso = indice + 1
  return {
    id: paso,
    izquierda: `${((paso * 37) % 100) + 0.5}%`,
    retardo: `${(((paso * 53) % 90) / 10).toFixed(1)}s`,
    duracion: `${(7 + ((paso * 29) % 70) / 10).toFixed(1)}s`,
    tamano: `${3 + ((paso * 13) % 4)}px`,
    opacidad: (0.18 + ((paso * 11) % 22) / 100).toFixed(2),
    deriva: `${(paso % 2 === 0 ? 1 : -1) * (6 + ((paso * 7) % 18))}px`,
  }
})
</script>

<template>
  <span
    v-if="muestraLogo"
    class="christmas-hat"
    aria-hidden="true"
    data-testid="christmas-hat"
  >
    <svg viewBox="0 0 48 48" focusable="false">
      <path
        class="christmas-hat-body"
        d="M6 30C12 15 24 6 33 6c7 0 10 5 7 10-4 7 0 11 2 14Z"
      />
      <path
        class="christmas-hat-shade"
        d="M32.6 23.6c1.9-3.2 2.3-6.6 1-8.8-1.1-1.9-3.2-2.8-5.4-2.6 2.4-2.2 5.6-2 7.5 1.2 2.3 3.8.7 7.6-3.1 10.2Z"
      />
      <circle class="christmas-hat-pom" cx="40.6" cy="12" r="4.4" />
      <rect class="christmas-hat-brim" x="4" y="28.6" width="40" height="10.4" rx="5.2" />
    </svg>
  </span>

  <div
    v-if="muestraTopbar"
    class="christmas-garland"
    aria-hidden="true"
    data-testid="christmas-garland"
  >
    <span class="christmas-garland-wire"></span>
    <span
      v-for="luz in LUCES"
      :key="luz.id"
      class="christmas-light"
      :class="`christmas-light--${luz.color}`"
      :style="{ left: luz.izquierda, animationDelay: luz.retardo }"
    ></span>
  </div>

  <div
    v-if="muestraNieve"
    class="christmas-snow"
    aria-hidden="true"
    data-testid="christmas-snow"
  >
    <span
      v-for="copo in copos"
      :key="copo.id"
      class="christmas-flake"
      data-testid="christmas-flake"
      :style="{
        left: copo.izquierda,
        width: copo.tamano,
        height: copo.tamano,
        opacity: copo.opacidad,
        animationDelay: copo.retardo,
        animationDuration: copo.duracion,
        '--flake-drift': copo.deriva,
      }"
    ></span>
  </div>
</template>
