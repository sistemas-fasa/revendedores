<template>
  <div>
    <p v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800" role="alert">
      {{ error }}
    </p>
    <p v-else-if="!grupos.length && cargando" class="py-3 text-sm text-gray-600" aria-live="polite">Cargando actividad…</p>
    <p v-else-if="!grupos.length" class="py-3 text-sm text-gray-600">Sin actividad registrada.</p>

    <div v-for="grupo in grupos" :key="grupo.dia" class="mt-3">
      <h3 class="text-sm font-bold uppercase tracking-wide text-gray-600">{{ grupo.etiqueta }}</h3>
      <ul class="mt-2 space-y-2">
        <li v-for="evento in grupo.eventos" :key="evento.id" class="evento">
          <span class="evento__hora">{{ hora(evento.fecha_hora) }}</span>
          <div class="min-w-0">
            <p v-if="mostrarCliente && evento.cliente" class="evento__cliente">
              <RouterLink :to="`/staff/clientes/${evento.cliente.id}`">{{ evento.cliente.nombre }}</RouterLink>
              <span v-if="evento.cliente.numero_cliente"> · N° {{ evento.cliente.numero_cliente }}</span>
            </p>
            <p class="evento__titulo">{{ evento.titulo }}</p>
            <p v-if="evento.detalle" class="evento__detalle">{{ evento.detalle }}</p>
          </div>
          <span class="evento__tipo" :class="claseTipo(evento)">{{ etiquetaTipo(evento) }}</span>
        </li>
      </ul>
    </div>

    <button
      v-if="hayMas"
      type="button"
      class="mt-4 min-h-11 rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
      :disabled="cargando"
      @click="$emit('ver-mas')"
    >{{ cargando ? 'Cargando…' : 'Ver más' }}</button>
  </div>
</template>

<script setup>
import { formatHora } from '@/utils/staff'

defineProps({
  grupos: { type: Array, default: () => [] },
  cargando: { type: Boolean, default: false },
  error: { type: String, default: '' },
  hayMas: { type: Boolean, default: false },
  mostrarCliente: { type: Boolean, default: false },
})

defineEmits(['ver-mas'])

const hora = (fecha) => formatHora(fecha)

const etiquetaTipo = (evento) => {
  if (evento.tipo === 'ingreso') return 'Ingreso'
  if (evento.tipo === 'descarga') return 'Descarga'
  return 'Vio'
}

const claseTipo = (evento) => {
  if (evento.tipo === 'ingreso') return 'evento__tipo--ingreso'
  if (evento.tipo === 'descarga') return 'evento__tipo--descarga'
  return 'evento__tipo--visto'
}
</script>

<style scoped>
.evento {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) auto;
  gap: 8px;
  align-items: start;
  padding: 8px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}
.evento__hora { font-size: 12px; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--color-text-muted); padding-top: 2px; }
.evento__cliente { font-size: 12px; font-weight: 700; color: var(--color-text-muted); overflow-wrap: anywhere; }
.evento__cliente a { position: relative; display: inline-block; color: var(--color-accent); text-decoration: underline; text-underline-offset: 2px; }
/* Área táctil de 44 px sin agrandar la fila: 15 px de texto + 15 px arriba y abajo. */
.evento__cliente a::after { content: ''; position: absolute; inset: -15px 0; }
.evento__cliente a:hover { text-decoration-thickness: 2px; }
.evento__titulo { font-size: 14px; font-weight: 600; color: var(--color-text); overflow-wrap: anywhere; }
.evento__detalle { font-size: 12px; color: var(--color-text-muted); }
.evento__tipo { border: 1px solid; border-radius: 999px; padding: 1px 8px; font-size: 11px; font-weight: 700; white-space: nowrap; }
.evento__tipo--ingreso { border-color: var(--color-blue-200); background: var(--color-blue-100); color: var(--color-blue-800); }
.evento__tipo--visto { border-color: var(--color-neutral-border); background: var(--color-neutral-soft); color: var(--color-text-strong); }
.evento__tipo--descarga { border-color: var(--color-success-border); background: var(--color-success-soft); color: var(--color-success-strong); }
</style>
