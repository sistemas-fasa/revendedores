<template>
  <article class="pedido-item">
    <div class="pedido-item__foto">
      <img
        class="product-photo h-full w-full rounded-lg border border-gray-200 object-contain p-1"
        :src="item.articulo.imagen || '/placeholder.png'"
        :alt="item.articulo.nombre"
        loading="lazy"
      >
    </div>

    <div class="pedido-item__datos">
      <p class="pedido-item__nombre">{{ item.articulo.nombre }}</p>
      <p class="pedido-item__meta">
        Clave {{ item.articulo.clave }} · {{ item.articulo.unidad || 'UN' }}
      </p>
      <p class="pedido-item__precio-movil">$ {{ money(item.precio_unitario) }} c/u</p>
    </div>

    <p class="pedido-item__precio">$ {{ money(item.precio_unitario) }}</p>

    <div class="pedido-item__cant">
      <div class="pedido-item__stepper">
        <button
          type="button"
          class="pedido-item__step"
          :disabled="bloqueado"
          :aria-label="`Restar ${item.articulo.nombre}`"
          @click="$emit('restar')"
        >−</button>
        <input
          type="number"
          class="pedido-item__input"
          :value="item.cantidad"
          :min="pasoCantidad(item.articulo)"
          :step="pasoCantidad(item.articulo)"
          :disabled="bloqueado"
          :aria-label="`Cantidad de ${item.articulo.nombre}`"
          @change="cambiarCantidad"
          @keydown.enter.prevent="cambiarCantidad"
        >
        <button
          type="button"
          class="pedido-item__step"
          :disabled="bloqueado"
          :aria-label="`Sumar ${item.articulo.nombre}`"
          @click="$emit('sumar')"
        >+</button>
      </div>
      <p v-if="ayuda" class="pedido-item__ayuda">{{ ayuda }}</p>
    </div>

    <p class="pedido-item__subtotal">$ {{ money(item.subtotal) }}</p>

    <button
      type="button"
      class="pedido-item__quitar"
      :disabled="bloqueado"
      :aria-label="`Quitar ${item.articulo.nombre} del pedido`"
      @click="$emit('quitar')"
    >Quitar</button>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { cajasPara, esM2, pasoCantidad } from '@/utils/cantidades'

const props = defineProps({
  item: { type: Object, required: true },
  bloqueado: { type: Boolean, default: false },
})

const emit = defineEmits(['sumar', 'restar', 'cantidad', 'quitar'])

const formateadorMoneda = new Intl.NumberFormat('es-AR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
const money = (value) => formateadorMoneda.format(Number(value) || 0)

const formatoM2 = (value) => Number(value).toLocaleString('es-AR', { maximumFractionDigits: 3 })
const formatoPeso = (value) => Number(value).toLocaleString('es-AR', { maximumFractionDigits: 3 })

const ayuda = computed(() => {
  const articulo = props.item?.articulo
  if (!articulo) return ''
  if (esM2(articulo)) {
    const paso = pasoCantidad(articulo)
    const cajas = cajasPara(props.item.cantidad, paso)
    return `${cajas} caja${cajas === 1 ? '' : 's'} · ${formatoM2(paso)} m²/caja`
  }
  if ((articulo.campoa1 || '').toLowerCase() === 'c') {
    return `${formatoPeso(articulo.peso)} kg por unidad`
  }
  return ''
})

// El padre normaliza la cantidad; si no cambia nada, el campo vuelve al valor válido.
const cambiarCantidad = (evento) => {
  emit('cantidad', evento.target.value)
  evento.target.value = props.item.cantidad
}
</script>

<style scoped>
.pedido-item {
  display: grid;
  grid-template-columns: 56px minmax(0, 1fr) auto;
  grid-template-areas:
    'foto datos quitar'
    'cant cant subtotal';
  align-items: center;
  column-gap: 8px;
  row-gap: 10px;
  padding: 12px 4px;
}

.pedido-item__foto {
  grid-area: foto;
  width: 56px;
  height: 56px;
}

.pedido-item__datos {
  grid-area: datos;
  min-width: 0;
}

.pedido-item__nombre {
  overflow-wrap: anywhere;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.25;
  color: var(--color-text);
}

.pedido-item__meta {
  margin-top: 2px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-muted);
}

.pedido-item__precio-movil {
  margin-top: 2px;
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--color-text-strong);
}

.pedido-item__precio {
  grid-area: precio;
  display: none;
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--color-text-strong);
  white-space: nowrap;
}

.pedido-item__cant {
  grid-area: cant;
  min-width: 0;
}

.pedido-item__stepper {
  display: grid;
  grid-template-columns: 44px minmax(44px, 1fr) 44px;
  max-width: 180px;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.pedido-item__step {
  min-height: 44px;
  font-size: 18px;
  font-weight: 900;
  color: var(--color-text);
  cursor: pointer;
}

.pedido-item__step:hover:not(:disabled) {
  background: var(--color-surface-muted);
}

.pedido-item__step:disabled,
.pedido-item__input:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.pedido-item__input {
  width: 100%;
  min-width: 0;
  height: 44px;
  border: 0;
  border-left: 1px solid var(--color-border);
  border-right: 1px solid var(--color-border);
  background: transparent;
  text-align: center;
  font-size: 14px;
  font-weight: 900;
  color: var(--color-text);
  appearance: textfield;
  -moz-appearance: textfield;
}

.pedido-item__input::-webkit-outer-spin-button,
.pedido-item__input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.pedido-item__ayuda {
  margin-top: 3px;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.15;
  color: var(--color-text-muted);
}

.pedido-item__subtotal {
  grid-area: subtotal;
  justify-self: end;
  font-size: 15px;
  font-weight: 900;
  font-variant-numeric: tabular-nums;
  color: var(--color-text);
  text-align: right;
  white-space: nowrap;
}

.pedido-item__quitar {
  grid-area: quitar;
  justify-self: end;
  min-height: 44px;
  padding: 0 6px;
  font-size: 12px;
  font-weight: 700;
  color: var(--color-danger-strong);
  cursor: pointer;
}

.pedido-item__quitar:hover:not(:disabled) {
  text-decoration: underline;
}

.pedido-item__quitar:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.pedido-item__step:focus-visible,
.pedido-item__input:focus-visible,
.pedido-item__quitar:focus-visible {
  outline: 2px solid var(--color-primary-600);
  outline-offset: 2px;
}

.pedido-item__input:focus-visible {
  outline-offset: -2px;
}

/* Columnas alineadas cuando la lista es ancha (escritorio). */
@container pedido-lista (min-width: 720px) {
  .pedido-item {
    grid-template-columns: 56px minmax(0, 1fr) 120px 168px 116px 72px;
    grid-template-areas: 'foto datos precio cant subtotal quitar';
    column-gap: 12px;
    row-gap: 0;
    padding: 10px 16px;
  }

  .pedido-item__precio {
    display: block;
    text-align: right;
  }

  .pedido-item__precio-movil {
    display: none;
  }

  .pedido-item__stepper {
    grid-template-columns: 32px minmax(0, 1fr) 32px;
    max-width: none;
  }

  .pedido-item__step,
  .pedido-item__input {
    min-height: 36px;
    height: 36px;
  }

  .pedido-item__quitar {
    min-height: 36px;
  }
}
</style>
