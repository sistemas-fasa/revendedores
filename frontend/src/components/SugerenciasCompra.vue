<template>
  <section v-if="visible" class="sugerencias" :class="{ 'sugerencias--interna': origen === 'relacionado' }" :aria-label="titulo">
    <header class="sugerencias__cabecera">
      <component :is="origen === 'relacionado' ? 'h4' : 'h2'" class="sugerencias__titulo">{{ titulo }}</component>
      <button type="button" class="sugerencias__cerrar" @click="cerrar">
        {{ origen === 'relacionado' ? 'Cerrar' : 'Ahora no' }}
      </button>
    </header>
    <ul>
      <li v-for="fila in filas" :key="fila.articulo.clave" class="sugerencias__fila">
        <div class="sugerencias__foto product-photo">
          <img v-if="fila.articulo.imagen" :src="fila.articulo.imagen" alt="" loading="lazy">
        </div>
        <div class="sugerencias__datos">
          <p class="sugerencias__nombre">{{ fila.articulo.nombre }}</p>
          <p class="sugerencias__meta">Clave {{ fila.articulo.clave }} · {{ fila.articulo.unidad }}</p>
          <p v-if="textoMotivo(fila)" class="sugerencias__meta">
            <span
              v-if="fila.motivo === 'oferta'"
              class="inline-flex max-w-full items-center rounded-full border border-green-200 bg-green-50 px-1.5 text-[11px] font-bold leading-snug text-green-800"
            >{{ textoMotivo(fila) }}</span>
            <span v-else>{{ textoMotivo(fila) }}</span>
          </p>
        </div>
        <p class="sugerencias__precio">{{ precioTexto(fila) }}</p>
        <button
          type="button"
          class="sugerencias__agregar"
          :disabled="bloqueado || agregando === fila.articulo.clave || enPedido(fila.articulo.clave)"
          :aria-label="enPedido(fila.articulo.clave) ? `${fila.articulo.nombre} ya está en el pedido` : `Agregar ${textoCantidad(fila.articulo, fila.cantidad)} de ${fila.articulo.nombre}`"
          @click="agregar(fila)"
        >
          {{ enPedido(fila.articulo.clave) ? 'En el pedido' : `Agregar ${textoCantidad(fila.articulo, fila.cantidad)}` }}
        </button>
      </li>
    </ul>
    <button
      v-if="!compacto && sugerencias.length > iniciales"
      type="button"
      class="sugerencias__mas"
      :aria-expanded="expandido"
      @click="expandido = !expandido"
    >{{ expandido ? 'Ver menos' : `Ver las ${sugerencias.length}` }}</button>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import api from '@/services/api'
import { cart } from '@/services/cart'
import { useAuthStore } from '@/stores/auth'
import Toast from '@/utils/toast'
import {
  FILAS_INICIALES, FILAS_INICIALES_CELULAR, estanOcultas, filasVisibles, ocultarSugerencias, origenRegistro,
  textoCantidad, textoMotivo,
} from '@/utils/sugerencias.js'

const props = defineProps({
  // 'comprar': "Para vos" (reposición, afines y ofertas). 'pedido': reposición.
  // 'relacionado': lo que se vende junto con `clave`.
  origen: { type: String, required: true },
  titulo: { type: String, required: true },
  clave: { type: String, default: '' },
  compacto: { type: Boolean, default: false },
  giro: { type: Number, default: 0 },
  bloqueado: { type: Boolean, default: false },
  modalidad: { type: String, default: 'retira' },
  conImpuestos: { type: Boolean, default: true },
  condicionPago: { type: [String, Number], default: '' },
})
const emit = defineEmits(['agregado', 'cerrar'])

const usuarioId = useAuthStore().user?.id
const sugerencias = ref([])
const precios = ref({})
const cerrada = ref(props.origen !== 'relacionado' && estanOcultas(localStorage, usuarioId, props.origen))
const expandido = ref(false)
const iniciales = props.origen !== 'relacionado' && window.innerWidth < 768
  ? FILAS_INICIALES_CELULAR
  : FILAS_INICIALES
const agregando = ref('')
let tokenPrecios = 0

const formatoPrecio = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const enPedido = (clave) => cart.items.some((item) => item.articulo.clave === clave)

const filas = computed(() => filasVisibles(sugerencias.value, {
  compacto: props.compacto, giro: props.giro, expandido: expandido.value, iniciales, enPedido,
}))
const visible = computed(() => !cerrada.value && filas.value.length > 0)

const precioTexto = ({ articulo }) => {
  const precio = Number(precios.value[articulo.clave])
  return precio > 0 ? `$ ${formatoPrecio.format(precio)}` : ''
}

// Mismos precios y condiciones que la lista de productos, sin registrar interés.
const cargarPrecios = async () => {
  if (!sugerencias.value.length) return
  const token = ++tokenPrecios
  precios.value = {} // nunca mostrar el precio de otra condición
  try {
    const { data } = await api.post('/api/consultar-precios-lote/', {
      claves: sugerencias.value.map((s) => s.articulo.clave),
      modalidad: props.modalidad,
      con_impuestos: props.conImpuestos,
      registrar: false,
      ...(props.condicionPago ? { condicion_pago: props.condicionPago } : {}),
    })
    if (token === tokenPrecios) precios.value = data.precios || {}
  } catch { /* se vuelve a pedir al agregar */ }
}

const cargar = async () => {
  try {
    const { data } = props.origen === 'relacionado'
      ? await api.get('/api/sugerencias/relacionados/', { params: { clave: props.clave } })
      : props.origen === 'comprar'
        ? await api.get('/api/sugerencias/para-vos/')
        : await api.get('/api/sugerencias/reposicion/')
    // Lo que ya está en el pedido no hace falta ofrecerlo.
    sugerencias.value = (data.results || []).filter((s) => !enPedido(s.articulo.clave))
    await cargarPrecios()
  } catch { /* sin sugerencias: la pantalla sigue igual */ }
}

const agregar = async (fila) => {
  const { articulo, cantidad } = fila
  if (agregando.value || props.bloqueado || enPedido(articulo.clave)) return
  agregando.value = articulo.clave
  try {
    if (!(Number(precios.value[articulo.clave]) > 0)) await cargarPrecios()
    const precio = Number(precios.value[articulo.clave])
    if (!(precio > 0)) throw new Error('sin precio')
    if (enPedido(articulo.clave)) return
    cart.add({ ...articulo, precio_lista: precio, mostrar_precio: true }, cantidad)
    Toast.show(`${articulo.nombre}: ${textoCantidad(articulo, cantidad)} agregado en el pedido`, 'success', 2500)
    api.post('/api/sugerencias/agregada/', { clave: articulo.clave, origen: origenRegistro(fila, props.origen), cantidad }).catch(() => {})
    emit('agregado', articulo)
  } catch {
    Toast.show(`No se pudo agregar ${articulo.nombre}. Probá de nuevo.`, 'error', 3500)
  } finally {
    agregando.value = ''
  }
}

const cerrar = () => {
  cerrada.value = true
  if (props.origen !== 'relacionado') ocultarSugerencias(localStorage, usuarioId, props.origen)
  emit('cerrar')
}

watch(() => [props.modalidad, props.conImpuestos, props.condicionPago], cargarPrecios)
onMounted(() => { if (!cerrada.value) cargar() })
</script>

<style scoped>
.sugerencias { container-type: inline-size; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); padding: 8px 12px; }
.sugerencias--interna { margin: 0 8px 8px; background: var(--color-surface-muted); }
.sugerencias__cabecera { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sugerencias__titulo { font-size: 15px; font-weight: 800; color: var(--color-text); }
.sugerencias__cerrar, .sugerencias__mas { min-height: 44px; padding: 0 8px; border-radius: 8px; font-size: 13px; font-weight: 700; color: var(--color-text-strong); }
.sugerencias__cerrar:hover, .sugerencias__mas:hover { color: var(--color-text); text-decoration: underline; }
.sugerencias__fila { display: grid; grid-template-columns: 44px minmax(0, 1fr) auto; grid-template-areas: 'foto datos datos' 'precio precio boton'; align-items: center; gap: 4px 10px; border-top: 1px solid var(--color-border); padding: 8px 0; }
.sugerencias__foto { grid-area: foto; width: 44px; height: 44px; overflow: hidden; border: 1px solid var(--color-border); border-radius: 8px; }
.sugerencias__foto img { width: 100%; height: 100%; object-fit: contain; padding: 2px; }
.sugerencias__datos { grid-area: datos; min-width: 0; }
.sugerencias__nombre { overflow-wrap: anywhere; font-size: 14px; font-weight: 700; line-height: 1.25; color: var(--color-text); }
.sugerencias__meta { overflow-wrap: anywhere; font-size: 12px; line-height: 1.35; color: var(--color-text-strong); }
.sugerencias__precio { grid-area: precio; font-size: 14px; font-weight: 800; white-space: nowrap; color: var(--color-text); }
.sugerencias__agregar { grid-area: boton; min-height: 44px; min-width: 112px; border: 1px solid var(--color-border-strong, var(--color-border)); border-radius: 8px; background: var(--color-surface); padding: 0 12px; font-size: 13px; font-weight: 800; color: var(--color-text); }
.sugerencias__agregar:hover:not(:disabled) { border-color: var(--color-accent); }
.sugerencias__agregar:disabled { cursor: default; color: var(--color-text-strong); }
.sugerencias button:focus-visible { outline: 2px solid var(--color-accent); outline-offset: 2px; }
@container (min-width: 560px) {
  .sugerencias__fila { grid-template-columns: 44px minmax(0, 1fr) auto auto; grid-template-areas: 'foto datos precio boton'; padding: 6px 0; }
}
</style>
