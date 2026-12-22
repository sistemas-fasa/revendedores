<template>
  <span
    class="stock-badge"
    :class="[`stock-badge--${estado}`, { 'stock-badge--full': full, 'stock-badge--sm': small }]"
    :title="etiqueta"
  >
    <span class="stock-badge__dot" aria-hidden="true"></span>
    <span class="stock-badge__label">{{ etiqueta }}</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  estado: { type: String, default: 'sin_datos' },
  full: { type: Boolean, default: false },
  small: { type: Boolean, default: false },
})

const etiquetas = {
  verde: 'Stock normal',
  amarillo: 'Stock bajo',
  rojo: 'Consultar',
  sin_datos: 'Consultar',
}

const etiqueta = computed(() => etiquetas[props.estado] || etiquetas.sin_datos)
</script>

<style scoped>
.stock-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border-radius: 9999px;
  padding: 3px 10px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.4;
  border: 1px solid transparent;
  white-space: nowrap;
}
.stock-badge--full {
  width: 100%;
  justify-content: center;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 14px;
}
.stock-badge--sm {
  gap: 3px;
  padding: 0 4px;
  font-size: 11px;
  line-height: 1.2;
}
.stock-badge--sm .stock-badge__dot {
  width: 5px;
  height: 5px;
}
.stock-badge--sm.stock-badge--full {
  padding: 6px 10px;
  font-size: 12px;
}
.stock-badge__dot {
  width: 8px;
  height: 8px;
  border-radius: 9999px;
  background: currentColor;
  flex-shrink: 0;
}
.stock-badge--verde { background: var(--color-success-soft); color: var(--color-success-strong); border-color: var(--color-success-border); }
.stock-badge--amarillo { background: var(--color-warning-soft); color: var(--color-warning-strong); border-color: var(--color-warning-border); }
.stock-badge--rojo { background: var(--color-danger-soft); color: var(--color-danger-strong); border-color: var(--color-danger-border); }
.stock-badge--sin_datos { background: var(--color-neutral-soft); color: var(--color-neutral-text); border-color: var(--color-neutral-border); }
</style>
