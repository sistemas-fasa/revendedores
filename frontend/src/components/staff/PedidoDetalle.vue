<template>
  <section
    :id="`detalle-pedido-${pedido.id}`"
    class="detalle"
    :aria-label="`Detalle del pedido ${pedido.id}`"
  >
    <header class="detalle__cabecera">
      <h3 class="detalle__titulo">Pedido #{{ pedido.id }}</h3>
      <span class="detalle__estado" :class="claseEstado(pedido.estado)">
        {{ textoEstado(pedido.estado) }}
      </span>
    </header>

    <dl class="detalle__resumen">
      <div><dt>Fecha</dt><dd>{{ formatDateTime(pedido.fecha_creacion) }}</dd></div>
      <div><dt>Entrega</dt><dd>{{ pedido.modalidad === 'reparto' ? 'Reparto' : 'Retira' }}</dd></div>
      <div><dt>Condición</dt><dd>{{ condicion }}</dd></div>
      <div><dt>Impuestos</dt><dd>{{ pedido.con_impuestos ? 'Con impuestos' : 'Sin impuestos' }}</dd></div>
    </dl>

    <h4 class="detalle__subtitulo">Productos ({{ items.length }})</h4>
    <ul class="detalle__items">
      <li v-for="item in items" :key="item.id" class="detalle__item">
        <div class="detalle__foto">
          <img
            v-if="item.articulo_detalle?.imagen"
            :src="item.articulo_detalle.imagen"
            :alt="item.articulo_detalle.nombre"
            loading="lazy"
            class="h-full w-full object-contain p-1"
          >
          <span v-else class="detalle__sin-foto">Sin imagen</span>
        </div>
        <div class="detalle__item-datos">
          <p class="detalle__item-nombre">{{ item.articulo_detalle?.nombre || 'Producto' }}</p>
          <p class="detalle__item-meta">
            Clave {{ item.articulo_detalle?.clave || item.articulo }} · {{ item.articulo_detalle?.unidad || 'UN' }}
          </p>
        </div>
        <p class="detalle__item-cifra detalle__item-cantidad">x {{ formatearCantidad(item.cantidad) }} {{ item.articulo_detalle?.unidad || 'UN' }}</p>
        <p class="detalle__item-cifra detalle__item-precio">$ {{ formatearMoneda(item.precio_unitario) }}</p>
        <p class="detalle__item-subtotal">$ {{ formatearMoneda(item.subtotal) }}</p>
      </li>
    </ul>
    <p v-if="!items.length" class="detalle__vacio">El pedido no tiene artículos.</p>

    <p v-if="observaciones" class="detalle__observaciones">
      <strong>Observaciones:</strong> {{ observaciones }}
    </p>

    <p class="detalle__total">Total: <span>$ {{ formatearMoneda(pedido.total) }}</span></p>

    <PedidoNotas :pedido="pedido" @nota-agregada="$emit('nota-agregada', pedido)" />

    <section aria-labelledby="correos-pedido">
      <h4 id="correos-pedido" class="detalle__subtitulo">Correos de notificación</h4>
      <ul class="detalle__correos">
        <li v-for="correo in correos" :key="correo.destinatario" class="detalle__correo">
          <div class="detalle__correo-fila">
            <span class="font-semibold">{{ correo.etiqueta }}</span>
            <span class="detalle__correo-estado" :class="{ 'detalle__correo-estado--error': correo.estado === 'FALLIDO' }">
              {{ textoCorreo(correo.estado) }}
            </span>
            <span v-if="correo.intentos" class="text-xs text-gray-600">{{ correo.intentos }} intento(s)</span>
            <span v-if="correo.enviadoAt" class="text-xs text-gray-600">{{ formatDate(correo.enviadoAt) }}</span>
            <button
              type="button"
              class="ml-auto min-h-11 rounded-lg border border-gray-300 bg-white px-3 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
              :disabled="Boolean(enviando)"
              @click="$emit('reenviar', { pedido, destino: correo.destinatario })"
            >
              {{ enviando === `${pedido.id}-${correo.destinatario}` ? 'Reenviando…' : 'Reenviar' }}
            </button>
          </div>
          <p v-if="correo.error" class="detalle__correo-error" role="alert">{{ correo.error }}</p>
        </li>
      </ul>
    </section>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { formatDate } from '@/utils/fechas'
import {
  claseEstado,
  correosDePedido,
  formatDateTime,
  formatearCantidad,
  formatearMoneda,
  textoCorreo,
  textoEstado,
} from '@/utils/staff'
import PedidoNotas from '@/components/staff/PedidoNotas.vue'

const props = defineProps({
  pedido: { type: Object, required: true },
  enviando: { type: String, default: '' },
})

defineEmits(['reenviar', 'nota-agregada'])

const items = computed(() => props.pedido.items || [])
const correos = computed(() => correosDePedido(props.pedido))
const condicion = computed(() => {
  const snapshot = props.pedido.cliente_snapshot || {}
  return snapshot.condicion_pago_nombre || props.pedido.condicion_pago || 'Sin condición'
})
const observaciones = computed(() => (props.pedido.cliente_snapshot || {}).observaciones || '')
</script>

<style scoped>
.detalle {
  margin-top: 8px;
  padding: 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
}
.detalle__cabecera { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.detalle__titulo { font-size: 18px; font-weight: 800; color: var(--color-text); }
.detalle__estado { border: 1px solid; border-radius: 999px; padding: 2px 10px; font-size: 12px; font-weight: 700; }
.detalle__resumen { display: grid; gap: 8px; margin: 12px 0; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
.detalle__resumen dt { font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--color-text-muted); }
.detalle__resumen dd { font-size: 14px; font-weight: 600; color: var(--color-text); }
.detalle__subtitulo { margin: 14px 0 8px; font-size: 15px; font-weight: 800; color: var(--color-text); }
.detalle__items { display: grid; gap: 8px; }
.detalle__item {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr) auto;
  grid-template-areas: 'foto datos subtotal' 'foto cantidad precio';
  gap: 4px 10px;
  align-items: center;
  padding: 8px;
  border-radius: var(--radius-md);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
}
.detalle__foto { grid-area: foto; width: 48px; height: 48px; display: flex; align-items: center; justify-content: center; border-radius: var(--radius-md); background: #fff; overflow: hidden; }
.detalle__sin-foto { font-size: 9px; color: var(--color-neutral-text); text-align: center; }
.detalle__item-datos { grid-area: datos; min-width: 0; }
.detalle__item-nombre { font-size: 14px; font-weight: 700; overflow-wrap: anywhere; color: var(--color-text); }
.detalle__item-meta { font-size: 12px; color: var(--color-text-muted); }
.detalle__item-cifra { font-size: 13px; font-variant-numeric: tabular-nums; color: var(--color-text-strong); }
.detalle__item-cantidad { grid-area: cantidad; }
.detalle__item-precio { grid-area: precio; }
.detalle__item-subtotal { grid-area: subtotal; justify-self: end; font-weight: 800; font-variant-numeric: tabular-nums; color: var(--color-text); }
.detalle__vacio { font-size: 14px; color: var(--color-text-muted); }
.detalle__observaciones { margin-top: 12px; padding: 8px 10px; border-radius: var(--radius-md); background: var(--color-warning-soft); color: var(--color-warning-strong); font-size: 14px; }
.detalle__total { margin-top: 12px; text-align: right; font-size: 16px; font-weight: 800; color: var(--color-text); }
.detalle__correos { display: grid; gap: 8px; }
.detalle__correo { padding: 10px; border-radius: var(--radius-md); border: 1px solid var(--color-border); background: var(--color-surface); }
.detalle__correo-fila { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.detalle__correo-estado { border-radius: 999px; padding: 1px 8px; font-size: 12px; font-weight: 700; background: var(--color-success-soft); color: var(--color-success-strong); }
.detalle__correo-estado--error { background: var(--color-danger-soft); color: var(--color-danger-strong); }
.detalle__correo-error { margin-top: 6px; font-size: 13px; color: var(--color-danger-strong); overflow-wrap: anywhere; }

@media (min-width: 720px) {
  .detalle__item {
    grid-template-columns: 48px minmax(0, 1fr) 80px 120px 120px;
    grid-template-areas: 'foto datos cantidad precio subtotal';
  }
}
</style>
