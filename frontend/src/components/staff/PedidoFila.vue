<template>
  <article class="pedido-fila">
    <div class="pedido-fila__numero">
      <button
        type="button"
        class="pedido-fila__ver min-h-11 rounded-lg px-2 text-left font-bold text-red-700 underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        :aria-expanded="abierto ? 'true' : 'false'"
        :aria-controls="`detalle-pedido-${pedido.id}`"
        @click="$emit('abrir', pedido)"
      >
        #{{ pedido.id }}
        <span class="sr-only">{{ abierto ? 'Ocultar detalle' : 'Ver detalle' }}</span>
      </button>
    </div>

    <div class="pedido-fila__cliente">
      <RouterLink
        v-if="pedido.cliente_id"
        :to="`/staff/clientes/${pedido.cliente_id}`"
        class="font-semibold text-gray-900 underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
      >{{ nombre || pedido.usuario_nombre }}</RouterLink>
      <span v-else class="font-semibold text-gray-900">{{ nombre || pedido.usuario_nombre }}</span>
      <span v-if="numero" class="text-xs text-gray-600">N° {{ numero }}</span>
      <span v-if="notas" class="pedido-fila__notas">{{ notas }}</span>
    </div>

    <p class="pedido-fila__meta pedido-fila__fecha">{{ formatDateTime(pedido.fecha_creacion) }}</p>
    <p class="pedido-fila__meta pedido-fila__entrega">{{ pedido.modalidad === 'reparto' ? 'Reparto' : 'Retira' }}</p>
    <p class="pedido-fila__total">$ {{ formatearMoneda(pedido.total) }}</p>

    <label class="pedido-fila__estado">
      <span class="sr-only">Estado del pedido #{{ pedido.id }}</span>
      <select
        class="min-h-11 w-full rounded-lg border border-gray-300 bg-white py-0 pl-2 pr-8 text-sm font-semibold text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        :value="pedido.estado"
        :disabled="guardando"
        @change="alCambiarEstado"
      >
        <option v-for="estado in ESTADOS_PEDIDO" :key="estado.value" :value="estado.value">
          {{ estado.label }}
        </option>
      </select>
    </label>

    <p
      v-if="hayFalloCorreo(pedido)"
      class="pedido-fila__alerta"
      role="alert"
    >Un correo del pedido no se pudo enviar. Abrilo para ver el detalle.</p>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { ESTADOS_PEDIDO, formatDateTime, formatearMoneda, hayFalloCorreo, nombreClientePedido, numeroClientePedido, textoCantidadNotas } from '@/utils/staff'

const props = defineProps({
  pedido: { type: Object, required: true },
  abierto: { type: Boolean, default: false },
  guardando: { type: Boolean, default: false },
})

const emit = defineEmits(['abrir', 'cambio-estado'])

const nombre = nombreClientePedido(props.pedido)
const numero = numeroClientePedido(props.pedido)
const notas = computed(() => textoCantidadNotas(props.pedido.notas_cantidad))

// El selector vuelve al estado conocido: el padre lo actualiza al guardar.
const alCambiarEstado = (evento) => {
  const nuevo = evento.target.value
  evento.target.value = props.pedido.estado
  emit('cambio-estado', { pedido: props.pedido, estado: nuevo })
}
</script>

<style scoped>
.pedido-fila {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-areas:
    'numero estado'
    'cliente cliente'
    'fecha entrega'
    'total total'
    'alerta alerta';
  gap: 6px 12px;
  align-items: center;
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.pedido-fila__numero { grid-area: numero; }
.pedido-fila__cliente { grid-area: cliente; min-width: 0; display: flex; flex-wrap: wrap; gap: 6px; align-items: baseline; }
/* Enlace al cliente: área táctil de 44 px sin agrandar la fila. */
.pedido-fila__cliente a { display: inline-flex; align-items: center; min-height: 44px; }
.pedido-fila__meta { font-size: 13px; color: var(--color-text-muted); }
.pedido-fila__fecha { grid-area: fecha; }
.pedido-fila__entrega { grid-area: entrega; }
.pedido-fila__total { grid-area: total; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--color-text); }
.pedido-fila__notas {
  border: 1px solid var(--color-blue-200);
  border-radius: 999px;
  padding: 0 8px;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-blue-800);
  background: var(--color-blue-100);
  white-space: nowrap;
}
.pedido-fila__estado { grid-area: estado; min-width: 160px; }
.pedido-fila__alerta {
  grid-area: alerta;
  border-radius: var(--radius-md);
  background: var(--color-warning-soft);
  border: 1px solid var(--color-warning-border);
  color: var(--color-warning-strong);
  padding: 6px 8px;
  font-size: 12px;
  font-weight: 600;
}

@media (max-width: 899px) {
  /* El margen negativo compensa el alto táctil: la fila crece a lo sumo lo mismo. */
  .pedido-fila__cliente a { margin-block: -12px; }
}

@media (min-width: 900px) {
  .pedido-fila {
    grid-template-columns: 70px minmax(0, 1.6fr) 110px 90px 110px 210px;
    grid-template-areas:
      'numero cliente fecha entrega total estado'
      'alerta alerta alerta alerta alerta alerta';
    padding: 10px 14px;
  }
}
</style>
