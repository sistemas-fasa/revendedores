<template>
  <article class="product-row" :aria-labelledby="tituloId">
    <div class="product-row__main">
      <!-- Foto 64 px: abre el modal de imagen. Sin foto, recuadro no clicable. -->
      <div class="product-row__foto product-photo product-photo-tint flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-gray-200">
        <button
          v-if="articulo.imagen"
          type="button"
          class="flex h-full w-full items-center justify-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-red-500"
          :aria-label="`Ver imagen de ${articulo.nombre}`"
          @click="$emit('open-image')"
        >
          <img :src="articulo.imagen" alt="" class="h-full w-full object-contain p-1" />
        </button>
        <div v-else class="flex h-full w-full items-center justify-center px-1 text-center text-[10px] font-semibold text-[#5f6772]">
          Sin imagen
        </div>
      </div>

      <!-- Nombre, clave, unidad, stock, etiquetas y "Ver detalle" -->
      <div class="product-row__nombre">
        <h3
          :id="tituloId"
          class="product-row__titulo text-gray-950"
          :title="articulo.nombre"
          v-html="nombreHtml"
        ></h3>
        <button
          type="button"
          class="product-row__fav"
          :class="{ 'product-row__fav--activo': esFavorito }"
          :aria-label="esFavorito ? `Quitar ${articulo.nombre} de favoritos` : `Agregar ${articulo.nombre} a favoritos`"
          :aria-pressed="esFavorito ? 'true' : 'false'"
          @click="$emit('toggle-favorite')"
        >
          <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" :class="{ 'fill-current': esFavorito }" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z" />
          </svg>
        </button>
      </div>

      <p class="product-row__meta">
        <span>Clave <span class="font-semibold text-gray-800" v-html="claveHtml"></span></span>
        <span aria-hidden="true">·</span>
        <span>{{ articulo.unidad }}</span>
        <StockBadge :estado="estadoStock" small />
        <span v-if="esOferta" class="product-tag border-green-200 bg-green-50 text-green-800">
          Oferta<template v-if="ofertaVence">, vence {{ ofertaVence }}</template>
        </span>
        <span v-if="esDiscontinuado" class="product-tag border-amber-200 bg-amber-50 text-amber-950">Discontinuado</span>
        <span v-if="esDestacado" class="product-tag border-red-200 bg-red-50 text-red-700">Destacado</span>
        <button
          type="button"
          class="product-row__detail"
          :aria-expanded="expandido ? 'true' : 'false'"
          :aria-controls="detalleId"
          @click="alternarDetalle"
        >
          Ver detalle
          <svg xmlns="http://www.w3.org/2000/svg" class="h-3 w-3 transition-transform" :class="{ 'rotate-180': expandido }" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
          </svg>
        </button>
      </p>

      <!-- Precio: color de texto normal; el rojo queda para la acción -->
      <div class="product-row__precio">
        <p v-if="mostrarPrecio" class="product-row__precio-texto text-gray-950">
          $ {{ precioTexto }}
        </p>
        <button
          v-else-if="articulo.precioError"
          type="button"
          class="product-row__retry rounded-lg border border-amber-300 bg-amber-50 px-2 py-1.5 text-[11px] font-bold text-amber-800 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500"
          @click="$emit('retry-price')"
        >
          Reintentar precio
        </button>
        <div v-else class="product-row__precio-cargando" aria-live="polite">
          <span v-if="articulo.consultandoPrecio">Consultando…</span>
          <span v-else>Cargando precio…</span>
        </div>
      </div>

      <!-- Cantidad -->
      <div v-if="mostrarPrecio" class="product-row__cant">
        <div class="product-row__stepper">
          <button
            type="button"
            class="product-row__step"
            :aria-label="`Restar ${articulo.nombre}`"
            @click="$emit('decrement')"
          >−</button>
          <input
            type="number"
            :min="step"
            :step="step"
            :value="cantidad"
            :aria-label="`Cantidad de ${articulo.nombre}`"
            class="product-row__input"
            @change="$emit('set-cantidad', $event.target.value)"
          />
          <button
            type="button"
            class="product-row__step"
            :aria-label="`Sumar ${articulo.nombre}`"
            @click="$emit('increment')"
          >+</button>
        </div>
        <p v-if="ayudaCajas" class="product-row__ayuda">{{ ayudaCajas }}</p>
      </div>

      <!-- Agregar / actualizar / en el pedido -->
      <button
        v-if="mostrarPrecio"
        type="button"
        class="product-row__accion ui-button"
        :class="estado === 'en_pedido'
          ? 'cursor-default border border-gray-300 bg-gray-100 text-gray-600'
          : 'ui-button-primary shadow-sm'"
        :disabled="estado === 'en_pedido'"
        @click="$emit('add')"
      >
        <svg v-if="estado === 'en_pedido'" xmlns="http://www.w3.org/2000/svg" class="product-row__accion-icono h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
        </svg>
        <svg v-else xmlns="http://www.w3.org/2000/svg" class="product-row__accion-icono product-row__carrito h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 3h2l.4 2M7 13h10l4-8H5.4M7 13L5.4 5M7 13l-2.293 2.293c-.63.63-.184 1.707.707 1.707H17m0 0a2 2 0 100 4 2 2 0 000-4zm-8 2a2 2 0 11-4 0 2 2 0 014 0z" />
        </svg>
        <span>{{ etiquetaBoton }}</span>
      </button>
    </div>

    <!-- Detalle desplegado en la misma fila -->
    <div v-show="expandido" :id="detalleId" class="product-row__detalle">
      <dl class="product-row__detalle-grid">
        <div>
          <dt class="font-semibold text-gray-500">Peso</dt>
          <dd class="font-bold text-gray-900">{{ articulo.peso }}</dd>
        </div>
        <div>
          <dt class="font-semibold text-gray-500">IVA</dt>
          <dd class="font-bold text-gray-900">{{ articulo.iva }}%</dd>
        </div>
        <div>
          <dt class="font-semibold text-gray-500">Última actualización</dt>
          <dd class="font-bold text-gray-900">{{ ultimaActualizacion || 'Sin dato' }}</dd>
        </div>
        <div v-if="esOferta && ofertaVence">
          <dt class="font-semibold text-gray-500">Vence la oferta</dt>
          <dd class="font-bold text-gray-900">{{ ofertaVence }}</dd>
        </div>
      </dl>
    </div>
  </article>
</template>

<script setup>
import { computed, ref, useId } from 'vue'
import StockBadge from '@/components/StockBadge.vue'
import { ETIQUETAS_BOTON, estadoBoton, textoCajas } from '@/utils/productoFila.js'

const props = defineProps({
  articulo: { type: Object, required: true },
  nombreHtml: { type: String, default: '' },
  claveHtml: { type: String, default: '' },
  estadoStock: { type: String, default: 'sin_datos' },
  ofertaVence: { type: String, default: '' },
  ultimaActualizacion: { type: String, default: '' },
  precioTexto: { type: String, default: '' },
  cantidad: { type: Number, default: 1 },
  enPedido: { type: [Number, String], default: null },
})

const emit = defineEmits(['open-image', 'open-detail', 'toggle-favorite', 'decrement', 'increment', 'set-cantidad', 'retry-price', 'add'])

const uid = useId()
const tituloId = `${uid}-nombre`
const detalleId = `${uid}-detalle`

const expandido = ref(false)

function alternarDetalle() {
  expandido.value = !expandido.value
  // Solo al desplegar: cerrar no es una apertura.
  if (expandido.value) emit('open-detail')
}

const esOferta = computed(() => props.articulo?.oferta === 'S')
const esDiscontinuado = computed(() => props.articulo?.discontinuado === 'S')
const esDestacado = computed(() => Boolean(props.articulo?.destacado_avenida))
const esFavorito = computed(() => Boolean(props.articulo?.is_favorito))
const mostrarPrecio = computed(() => Boolean(props.articulo?.mostrar_precio && props.articulo?.precio_lista))

const m2 = computed(() => parseFloat(props.articulo?.mts2) || 0)
const esM2 = computed(() => (props.articulo?.campoa1 || '').toLowerCase() === 'a' && m2.value > 0)
const ayudaCajas = computed(() => (esM2.value ? textoCajas(props.cantidad, m2.value) : ''))
const step = computed(() => (esM2.value ? m2.value : 1))

const estado = computed(() => estadoBoton(props.cantidad, props.enPedido))
const etiquetaBoton = computed(() => ETIQUETAS_BOTON[estado.value])
</script>

<style scoped>
.product-row {
  padding: 4px 8px;
}

/*
  Dos renglones cuando el contenedor es angosto (menos de 680 px): foto + datos
  arriba; precio, cantidad y botón abajo. Se consulta el ancho real de la lista,
  no el del viewport: con el menú lateral abierto la lista mide mucho menos.
*/
.product-row__main {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr) auto auto;
  grid-template-areas:
    'foto nombre nombre nombre'
    'foto meta meta meta'
    'precio precio cant accion';
  align-items: center;
  column-gap: 8px;
  row-gap: 0;
}

.product-row__foto { grid-area: foto; }
.product-row__nombre { grid-area: nombre; min-width: 0; }
.product-row__meta { grid-area: meta; min-width: 0; }
.product-row__precio { grid-area: precio; min-width: 0; text-align: left; }
.product-row__cant { grid-area: cant; width: 108px; }
.product-row__accion { grid-area: accion; width: auto; min-width: 84px; }

.product-row__nombre {
  display: flex;
  align-items: flex-start;
  gap: 4px;
}

.product-row__titulo {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.18;
}

.product-row__fav {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  border-radius: 9999px;
  color: var(--color-text-muted);
  transition: color 0.15s ease;
}

/* Área táctil de 44 px sin empujar el contenido. */
.product-row__fav::after {
  content: '';
  position: absolute;
  inset: -8px;
}

.product-row__fav:hover,
.product-row__fav--activo {
  color: var(--color-accent);
}

.product-row__fav:focus-visible,
.product-row__detail:focus-visible,
.product-row__step:focus-visible,
.product-row__input:focus-visible,
.product-row__accion:focus-visible {
  outline: 2px solid var(--color-primary-600);
  outline-offset: 2px;
}

.product-row__input:focus-visible {
  outline-offset: -2px;
}

.product-row__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  column-gap: 4px;
  row-gap: 1px;
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.2;
  color: var(--color-text-muted);
}

.product-row__detail {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  color: var(--color-accent);
}

.product-row__detail:hover {
  text-decoration: underline;
}

/* Área táctil ampliada sin ocupar lugar en el renglón. */
.product-row__detail::after {
  content: '';
  position: absolute;
  inset: -10px -6px;
}

.product-tag {
  display: inline-flex;
  align-items: center;
  border-width: 1px;
  border-radius: 9999px;
  padding: 0 4px;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.2;
  white-space: nowrap;
}

.product-row__precio-texto {
  font-size: 13px;
  font-weight: 900;
  line-height: 1.15;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.product-row__retry {
  max-width: 100%;
  min-height: 44px;
  white-space: nowrap;
}

.product-row__precio-cargando {
  border-radius: 6px;
  background: var(--color-surface-muted);
  padding: 6px 8px;
  font-size: 11px;
  color: var(--color-text-muted);
  animation: product-row-pulse 1.6s ease-in-out infinite;
}

.product-row__stepper {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr) 28px;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: var(--color-surface);
}

.product-row__step {
  height: 44px;
  font-weight: 900;
  color: var(--color-text);
}

.product-row__step:hover {
  background: var(--color-surface-muted);
}

.product-row__input {
  width: 100%;
  height: 44px;
  min-width: 0;
  border: 0;
  border-left: 1px solid var(--color-border);
  border-right: 1px solid var(--color-border);
  background: transparent;
  text-align: center;
  font-size: 13px;
  font-weight: 900;
  color: var(--color-text);
  appearance: textfield;
  -moz-appearance: textfield;
}

/* Ocultar las flechas nativas: se comían el último dígito ("2,2("). */
.product-row__input::-webkit-outer-spin-button,
.product-row__input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.product-row__ayuda {
  margin-top: 2px;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.1;
  color: var(--color-text-muted);
  white-space: nowrap;
}

.product-row__accion {
  min-height: 44px;
  padding: 0 6px;
  font-size: 10px;
  white-space: nowrap;
}

.product-row__accion-icono {
  display: none;
}

.product-row__detalle {
  margin-top: 6px;
  border-radius: 8px;
  background: var(--color-surface-muted);
  padding: 6px 10px;
}

.product-row__detalle-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 12px;
  row-gap: 2px;
  font-size: 11px;
}

/* 640 px o más: una sola línea con columnas de ancho fijo (precio, cantidad, botón). */
@container product-list (min-width: 640px) {
  .product-row {
    padding: 6px 16px;
  }

  .product-row__main {
    grid-template-columns: 64px minmax(0, 1fr) 128px 122px 124px;
    grid-template-areas:
      'foto nombre precio cant accion'
      'foto meta meta meta meta';
    column-gap: 12px;
  }

  .product-row__titulo { font-size: 15px; }
  .product-row__precio { text-align: right; }
  .product-row__precio-texto { font-size: 16px; }
  .product-row__cant { width: 122px; }
  .product-row__step,
  .product-row__input { height: 36px; }

  .product-row__retry { min-height: 36px; }

  .product-row__accion {
    width: 124px;
    min-width: 124px;
    min-height: 36px;
    padding: 0 6px;
    font-size: 12px;
  }
  .product-row__accion-icono { display: block; }
  .product-row__detalle-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .product-row__detalle { padding: 6px 12px; }
}

/*
  Entre 640 y 719 px (notebook de 1366×768): columnas más angostas para que la
  fila siga entrando en una línea. El nombre nunca se recorta: la medida o el
  color suelen estar al final.
*/
@container product-list (min-width: 640px) and (max-width: 719px) {
  .product-row__main {
    grid-template-columns: 64px minmax(0, 1fr) 104px 108px 108px;
    column-gap: 8px;
  }

  .product-row__cant { width: 108px; }

  .product-row__accion {
    width: 108px;
    min-width: 108px;
  }

  .product-row__accion-icono { display: none; }
}

@keyframes product-row-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.55; }
}

:deep(.search-highlight) {
  border-radius: 4px;
  background: var(--color-highlight-bg);
  color: var(--color-highlight-text);
  padding: 0 2px;
}

/* Recuadro de foto: gris en claro, blanco en oscuro (igual que la vista anterior). */
.product-photo-tint {
  background-color: var(--color-gray-100);
}

:root[data-theme="dark"] .product-photo-tint {
  background-color: #fff;
}
</style>
