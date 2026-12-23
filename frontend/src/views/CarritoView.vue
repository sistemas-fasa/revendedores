<template>
  <div class="cart-page ui-page space-y-6 xl:pb-8" :class="errorEnvio ? 'pb-44' : 'pb-32'">
    <PageHeader
      class="cart-header"
      title="Tu pedido"
      description="Ajustá cantidades, elegí las condiciones y enviá el pedido a Ventas FASA."
    >
      <template #actions>
        <ActionButton to="/productos" variant="secondary" class="min-h-11">
          Seguir comprando
        </ActionButton>
      </template>
    </PageHeader>

    <EmptyState
      v-if="cart.items.length === 0"
      title="Tu carrito está vacío"
      description="Buscá productos, agregá cantidades y armá el pedido para enviar a ventas."
    >
      <template #actions>
        <ActionButton to="/productos" class="min-h-11">
          Ver productos
        </ActionButton>
      </template>
    </EmptyState>

    <template v-else>
      <div class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px] xl:items-start">
        <div class="min-w-0 space-y-6">
          <p v-if="avisoCantidades" role="status" class="flex items-start justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900">
            <span>{{ avisoCantidades }}</span>
            <button type="button" class="min-h-11 min-w-11 shrink-0 text-lg leading-none" aria-label="Cerrar aviso de cantidades" @click="avisoCantidades = ''">×</button>
          </p>

          <p v-if="avisoTotal" role="status" class="rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm font-semibold text-blue-950">
            {{ avisoTotal }}
          </p>

          <div v-if="estadoPrecios.error" role="alert" class="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
            <p class="font-bold">No pudimos actualizar los precios.</p>
            <p class="mt-1">{{ mensajeErrorPrecios }}</p>
            <div class="mt-3 flex flex-wrap gap-2">
              <button
                v-if="itemConErrorPrecio"
                type="button"
                class="min-h-11 rounded-lg border border-red-300 bg-white px-3 text-sm font-bold text-red-800 hover:bg-red-100"
                @click="quitar(itemConErrorPrecio)"
              >
                Quitar {{ itemConErrorPrecio.articulo.nombre }}
              </button>
              <button
                type="button"
                class="min-h-11 rounded-lg bg-red-700 px-4 text-sm font-bold text-white hover:bg-red-800"
                @click="reintentarPrecios"
              >
                Reintentar
              </button>
            </div>
          </div>

          <section class="ui-panel overflow-hidden" aria-labelledby="lista-productos-titulo">
            <header class="flex flex-wrap items-center justify-between gap-2 border-b border-gray-200 px-4 py-3">
              <h2 id="lista-productos-titulo" class="text-lg font-black text-gray-950">Productos</h2>
              <span class="rounded-full bg-gray-100 px-3 py-1 text-xs font-bold text-gray-700">
                {{ cart.totalItems }} artículo{{ cart.totalItems === 1 ? '' : 's' }}
              </span>
            </header>

            <div class="cart-lista divide-y divide-gray-100 px-3 sm:px-4">
              <PedidoItemRow
                v-for="item in cart.items"
                :key="item.articulo.clave"
                :item="item"
                :bloqueado="enviando"
                @sumar="sumar(item)"
                @restar="restar(item)"
                @cantidad="aplicarCantidad(item, $event)"
                @quitar="quitar(item)"
              />
            </div>
          </section>

          <SugerenciasCompra
            v-if="condicionesListas"
            origen="pedido"
            titulo="¿Te olvidás de algo?"
            :bloqueado="enviando"
            :modalidad="modalidad"
            :con-impuestos="conImpuestos"
            :condicion-pago="condicionPago"
            @agregado="alAgregarSugerencia"
          />

          <section class="ui-panel condiciones-panel p-4 sm:p-5" aria-labelledby="condiciones-titulo">
            <h2 id="condiciones-titulo" class="text-lg font-black text-gray-950">Condiciones del pedido</h2>

            <div class="condiciones-grid mt-4 grid gap-4">
              <label class="block">
                <span class="mb-1 block text-sm font-bold text-gray-700">Modalidad</span>
                <select v-model="modalidad" :disabled="enviando" class="ui-field h-11 px-3 font-semibold">
                  <option value="retira">Retira en FASA</option>
                  <option value="reparto">Reparto</option>
                </select>
              </label>

              <label class="block">
                <span class="mb-1 block text-sm font-bold text-gray-700">Condición de pago</span>
                <select
                  v-if="!errorFormasPago"
                  v-model="condicionPago"
                  :disabled="enviando || cargandoFormasPago"
                  class="ui-field h-11 w-full px-3 font-semibold"
                >
                  <option v-if="formasPago.length === 0" :value="condicionPago">
                    {{ condicionPago ? 'Condición guardada' : 'Condición habitual de la cuenta' }}
                  </option>
                  <option v-for="forma in formasPago" :key="forma.id" :value="String(forma.id)">
                    {{ etiquetaFormaPago(forma) }}
                  </option>
                </select>
                <div v-else class="ui-field flex h-11 items-center px-3 text-sm font-semibold text-gray-700">
                  {{ condicionPago ? 'Se usa la condición guardada' : 'Se usa la condición habitual' }}
                </div>
                <p v-if="condicionPagoTexto.length > 30" class="mt-1 text-xs font-semibold leading-4 text-gray-600">
                  {{ condicionPagoTexto }}
                </p>
              </label>

              <label class="block">
                <span class="mb-1 block text-sm font-bold text-gray-700">Impuestos</span>
                <select v-model="conImpuestos" :disabled="enviando" class="ui-field h-11 px-3 font-semibold">
                  <option :value="true">Con impuestos</option>
                  <option :value="false">Sin impuestos</option>
                </select>
              </label>
            </div>

            <p v-if="errorFormasPago" role="status" class="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-900">
              No se pudo cargar la lista de condiciones de pago. Se usa la condición guardada.
            </p>

            <p v-if="modalidad === 'reparto'" class="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              Ventas confirmará disponibilidad de reparto y datos finales de entrega con la información de tu cuenta.
            </p>
          </section>

          <section class="ui-panel p-4 sm:p-5" aria-labelledby="observaciones-titulo">
            <div class="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="observaciones-titulo" class="text-lg font-black text-gray-950">
                Observaciones <span class="text-sm font-semibold text-gray-500">(opcional)</span>
              </h2>
              <span class="text-xs font-semibold text-gray-500">{{ observaciones.length }}/1000</span>
            </div>
            <textarea
              v-model="observaciones"
              :disabled="enviando"
              rows="4"
              maxlength="1000"
              placeholder="Referencias, horarios, aclaraciones de entrega u otra información para Ventas."
              aria-labelledby="observaciones-titulo"
              class="ui-field mt-3 px-3 py-2 text-sm"
            />
          </section>

          <section class="ui-panel p-4 sm:p-5 xl:hidden" aria-labelledby="resumen-compacto-titulo">
            <h2 id="resumen-compacto-titulo" class="text-lg font-black text-gray-950">Resumen</h2>
            <dl class="mt-3 flex flex-wrap items-baseline gap-x-8 gap-y-2 text-sm">
              <div class="flex items-baseline gap-2">
                <dt class="font-semibold text-gray-600">Artículos</dt>
                <dd class="text-lg font-bold text-gray-950">{{ cart.totalItems }}</dd>
              </div>
              <div class="flex items-baseline gap-2">
                <dt class="font-semibold text-gray-600">Peso estimado</dt>
                <dd class="text-lg font-bold text-gray-950">{{ pesoTexto }} kg</dd>
              </div>
            </dl>
            <p class="mt-3 rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm leading-5 text-blue-950">
              <strong>No se realiza ningún pago online.</strong> Este envío genera una solicitud de pedido.
              Ventas FASA confirmará disponibilidad, precio final y condiciones.
            </p>
          </section>
        </div>

        <aside class="hidden xl:block" aria-label="Resumen del pedido">
          <div class="sticky top-20 space-y-4 rounded-xl border border-gray-200 bg-white p-5 shadow-sm">
            <h2 class="text-sm font-bold uppercase tracking-wide text-red-700">Resumen</h2>

            <dl class="grid grid-cols-2 gap-3 text-sm">
              <div class="rounded-lg border border-gray-200 bg-gray-50 p-3">
                <dt class="text-xs font-semibold uppercase text-gray-500">Artículos</dt>
                <dd class="mt-1 text-lg font-bold text-gray-950">{{ cart.totalItems }}</dd>
              </div>
              <div class="rounded-lg border border-gray-200 bg-gray-50 p-3">
                <dt class="text-xs font-semibold uppercase text-gray-500">Peso estimado</dt>
                <dd class="mt-1 text-lg font-bold text-gray-950">{{ pesoTexto }} kg</dd>
              </div>
            </dl>

            <div class="flex items-end justify-between gap-3 border-t border-gray-100 pt-4">
              <span class="font-semibold text-gray-700">Total estimado</span>
              <strong class="text-2xl font-black text-gray-950">$ {{ money(cart.totalPrice) }}</strong>
            </div>

            <p class="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm leading-5 text-blue-950">
              <strong>No se realiza ningún pago online.</strong> Este envío genera una solicitud de pedido.
              Ventas FASA confirmará disponibilidad, precio final y condiciones.
            </p>

            <button
              type="button"
              class="pedido-cta w-full"
              :disabled="!puedeEnviar"
              @click="enviarPedido"
            >
              {{ etiquetaEnviar }}
            </button>

            <p v-if="errorEnvio" role="alert" class="rounded-lg bg-red-50 p-3 text-sm font-semibold text-red-800">
              {{ errorEnvio }}
            </p>

            <p class="text-center text-xs font-semibold text-gray-500">
              No se envía nada hasta presionar Enviar pedido.
            </p>
          </div>
        </aside>
      </div>
    </template>

    <div v-if="cart.items.length > 0" class="cart-barra">
      <p v-if="errorEnvio" role="alert" class="cart-barra__error">
        {{ errorEnvio }}
      </p>
      <div class="cart-barra__fila">
        <div class="min-w-0">
          <p class="cart-barra__condiciones">
            <span class="shrink-0">{{ modalidadTexto }} · {{ impuestosTexto }}</span>
            <span v-if="condicionPagoTexto" class="cart-barra__condicion" :title="condicionPagoTexto">
              · {{ condicionPagoTexto }}
            </span>
          </p>
          <p class="text-[11px] font-bold uppercase text-gray-500">Total estimado</p>
          <p class="text-lg font-black leading-tight text-gray-950">$ {{ money(cart.totalPrice) }}</p>
        </div>
        <button
          type="button"
          class="pedido-cta shrink-0"
          :disabled="!puedeEnviar"
          @click="enviarPedido"
        >
          {{ etiquetaEnviar }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { cart } from '@/services/cart'
import { crearActualizadorPrecios } from '@/utils/actualizacionPrecios'
import { cajasPara, esM2, normalizarCantidad, pasoCantidad, pesoItem, restarPaso, sumarPaso } from '@/utils/cantidades'
import ActionButton from '@/components/ui/ActionButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import PedidoItemRow from '@/components/PedidoItemRow.vue'
import SugerenciasCompra from '@/components/SugerenciasCompra.vue'

const router = useRouter()

const formateadorMoneda = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const formateadorPeso = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 3, maximumFractionDigits: 3 })
const formateadorCantidad = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 3 })

const money = (value) => formateadorMoneda.format(Number(value) || 0)

// === Condiciones: mismas claves y prioridad que ArticulosView ===
const savedModalidad = localStorage.getItem('articulos_modalidad')
const modalidad = ref(savedModalidad === 'reparto' ? 'reparto' : 'retira')
const savedImpuestos = localStorage.getItem('articulos_con_impuestos')
const conImpuestos = ref(savedImpuestos === null ? true : savedImpuestos === 'true')
const condicionPago = ref(localStorage.getItem('condicion_pago') || '')

const formasPago = ref([])
const condicionPagoDefaultId = ref('')
const cargandoFormasPago = ref(true)
const errorFormasPago = ref(false)
const condicionesListas = ref(false)

const guardarCondiciones = () => {
  localStorage.setItem('articulos_modalidad', modalidad.value)
  localStorage.setItem('articulos_con_impuestos', String(conImpuestos.value))
  localStorage.setItem('condicion_pago', condicionPago.value)
}

// Misma prioridad que loadSavedFilters: última elección válida, condición
// habitual del cliente, primera de la lista, o lo guardado si no hay lista.
const resolverCondicion = (lista, defaultId, guardada) => {
  const ids = lista.map((forma) => String(forma.id))
  if (guardada && ids.includes(String(guardada))) return String(guardada)
  if (defaultId && ids.includes(String(defaultId))) return String(defaultId)
  if (lista.length > 0) return String(lista[0].id)
  return guardada || ''
}

const etiquetaFormaPago = (forma) => {
  let etiqueta = forma.nombre || `Condición ${forma.id}`
  if (Number(forma.descuento) > 0) etiqueta += ` (−${forma.descuento}%)`
  if (Number(forma.punitorio) > 0) etiqueta += ` (+${forma.punitorio}%)`
  return etiqueta
}

const condicionPagoTexto = computed(() => {
  const forma = formasPago.value.find((f) => String(f.id) === String(condicionPago.value))
  if (forma) return etiquetaFormaPago(forma)
  return condicionPago.value ? 'Condición guardada' : 'Condición habitual de la cuenta'
})

const modalidadTexto = computed(() => (modalidad.value === 'reparto' ? 'Reparto' : 'Retira'))
const impuestosTexto = computed(() => (conImpuestos.value ? 'Con impuestos' : 'Sin impuestos'))

const cargarFormasPago = async () => {
  cargandoFormasPago.value = true
  errorFormasPago.value = false
  try {
    const response = await api.get('/api/formas-pago/')
    const payload = response.data
    // Compatibilidad: el backend nuevo devuelve {formas_pago, default_id}.
    const lista = Array.isArray(payload) ? payload : (payload.formas_pago || [])
    const defaultId = Array.isArray(payload) ? '' : (payload.default_id || '')
    formasPago.value = lista
    condicionPagoDefaultId.value = defaultId ? String(defaultId) : ''
    condicionPago.value = resolverCondicion(lista, condicionPagoDefaultId.value, condicionPago.value)
    guardarCondiciones()
  } catch (error) {
    // Sin lista se conserva la condición guardada y se puede enviar igual.
    errorFormasPago.value = true
  } finally {
    cargandoFormasPago.value = false
  }
}

// === Precios antes de enviar ===
const estadoPrecios = ref({ actualizando: false, listo: false, error: null })
const avisoTotal = ref('')
const enviando = ref(false)
const errorEnvio = ref('')

// Firma de cantidades: si cambia durante una actualización, la diferencia de
// total no se puede atribuir solo a los precios.
const firmaCantidades = () => cart.items
  .map((item) => `${item.articulo.clave}:${item.cantidad}`)
  .join('|')

let totalAntesActualizacion = null
let cantidadesAntesActualizacion = ''

const actualizador = crearActualizadorPrecios({
  actualizar: (condiciones) => cart.refreshPrices(condiciones),
  alCambiarEstado: (estado) => {
    estadoPrecios.value = estado
    if (estado.actualizando) {
      if (totalAntesActualizacion === null) {
        avisoTotal.value = ''
        totalAntesActualizacion = cart.totalPrice
        cantidadesAntesActualizacion = firmaCantidades()
      }
      return
    }
    if (estado.listo && totalAntesActualizacion !== null) {
      const totalAnterior = totalAntesActualizacion
      const diferencia = cart.totalPrice - totalAnterior
      // Solo se avisa si las cantidades no cambiaron: así la diferencia es de precios.
      if (firmaCantidades() === cantidadesAntesActualizacion && Math.abs(diferencia) > 0.004) {
        avisoTotal.value = `Actualizamos los precios: el total pasó de $ ${money(totalAnterior)} a $ ${money(cart.totalPrice)}`
      }
      totalAntesActualizacion = null
      return
    }
    if (estado.error) avisoTotal.value = ''
    totalAntesActualizacion = null
  },
})

const pedirPrecios = () => actualizador.pedir({
  modalidad: modalidad.value,
  con_impuestos: conImpuestos.value,
  condicion_pago: condicionPago.value,
})

const reintentarPrecios = () => actualizador.reintentar()

watch([modalidad, conImpuestos, condicionPago], () => {
  guardarCondiciones()
  if (condicionesListas.value) pedirPrecios()
}, { flush: 'sync' })

// Al cambiar cantidades o quitar productos el aviso anterior deja de ser válido.
watch(firmaCantidades, () => { avisoTotal.value = '' })

const mensajeErrorPrecio = computed(() => estadoPrecios.value.error?.message || '')

const claveErrorPrecio = computed(() => {
  const coincidencia = mensajeErrorPrecio.value.match(/precio de (.+?)\.?$/)
  return coincidencia ? coincidencia[1].trim() : ''
})

const itemConErrorPrecio = computed(() => {
  if (!claveErrorPrecio.value) return null
  return cart.items.find((item) => item.articulo.clave === claveErrorPrecio.value) || null
})

const mensajeErrorPrecios = computed(() => {
  if (!estadoPrecios.value.error) return ''
  if (claveErrorPrecio.value) {
    const nombre = itemConErrorPrecio.value?.articulo.nombre
    return nombre
      ? `No se pudo actualizar el precio de ${claveErrorPrecio.value} (${nombre}).`
      : `No se pudo actualizar el precio de ${claveErrorPrecio.value}.`
  }
  const mensaje = mensajeErrorPrecio.value
  if (!mensaje || /request failed with status code|network error|failed to fetch|timeout/i.test(mensaje)) {
    return 'No pudimos consultar los precios. Revisá tu conexión y reintentá.'
  }
  return mensaje
})

// === Cantidades ===
const avisoCantidades = ref('')

const normalizarCarrito = () => {
  const cambios = []
  cart.items.forEach((item) => {
    if (!esM2(item.articulo)) return
    const cantidadVieja = Number(item.cantidad) || 0
    const paso = pasoCantidad(item.articulo)
    const cajasMostradas = Math.max(1, Math.round(cantidadVieja / paso))
    const normalizada = normalizarCantidad(item.articulo, cantidadVieja)
    const cajas = cajasPara(normalizada, paso)
    if (Math.abs(normalizada - cantidadVieja) > 0.0005) {
      cart.updateQuantity(item.articulo.clave, normalizada)
    }
    if (cajas !== cajasMostradas) {
      cambios.push(`${item.articulo.nombre}: ${cajas} caja${cajas === 1 ? '' : 's'} (${formateadorCantidad.format(normalizada)} m²)`)
    }
  })
  if (cambios.length > 0) {
    avisoCantidades.value = `Ajustamos cantidades para que sean cajas completas: ${cambios.join('; ')}.`
  }
}

const aplicarCantidad = (item, valor) => {
  if (enviando.value) return
  cart.updateQuantity(item.articulo.clave, normalizarCantidad(item.articulo, valor))
}

const sumar = (item) => aplicarCantidad(item, sumarPaso(item.articulo, item.cantidad))
const restar = (item) => aplicarCantidad(item, restarPaso(item.articulo, item.cantidad))

const quitar = (item) => {
  if (enviando.value) return
  const repetir = estadoPrecios.value.actualizando || Boolean(estadoPrecios.value.error)
  cart.remove(item.articulo.clave)
  // Quitar un producto durante una actualización la repite, sin mostrar error.
  if (repetir && cart.items.length > 0) pedirPrecios()
}

// Si había una actualización de precios en curso, el pedido cambió y se repite.
const alAgregarSugerencia = () => {
  if (estadoPrecios.value.actualizando || estadoPrecios.value.error) pedirPrecios()
}

const pesoTexto = computed(() => formateadorPeso.format(
  cart.items.reduce((total, item) => total + pesoItem(item), 0)
))

// === Observaciones: borrador por usuario ===
const claveBorrador = () => {
  try {
    const user = JSON.parse(localStorage.getItem('user') || 'null')
    return user?.id != null ? `pedido_observaciones_user_${user.id}` : 'pedido_observaciones'
  } catch {
    return 'pedido_observaciones'
  }
}

const observaciones = ref(sessionStorage.getItem(claveBorrador()) || '')

watch(observaciones, (valor) => {
  try {
    if (valor) sessionStorage.setItem(claveBorrador(), valor)
    else sessionStorage.removeItem(claveBorrador())
  } catch {
    // sessionStorage puede estar lleno o bloqueado: el pedido sigue funcionando.
  }
})

// === Envío ===
const puedeEnviar = computed(() =>
  !enviando.value && estadoPrecios.value.listo && cart.items.length > 0
)

const etiquetaEnviar = computed(() => {
  if (enviando.value) return 'Enviando pedido…'
  if (estadoPrecios.value.error) return 'Enviar pedido'
  if (cargandoFormasPago.value || estadoPrecios.value.actualizando || !estadoPrecios.value.listo) {
    return 'Actualizando precios…'
  }
  return 'Enviar pedido'
})

const enviarPedido = async () => {
  if (!puedeEnviar.value) return
  enviando.value = true
  errorEnvio.value = ''
  try {
    const resultado = await cart.checkout(null, {
      modalidad: modalidad.value,
      con_impuestos: conImpuestos.value,
      condicion_pago: condicionPago.value || undefined,
      observaciones: observaciones.value,
    })
    if (!resultado.success) {
      errorEnvio.value = resultado.message || 'No se pudo enviar el pedido.'
      return
    }
    try { sessionStorage.removeItem(claveBorrador()) } catch { /* sin borrador */ }
    router.push(`/pedido-confirmado/${resultado.pedido?.id || ''}`)
  } catch (error) {
    errorEnvio.value = error?.message || 'No se pudo enviar el pedido.'
  } finally {
    enviando.value = false
  }
}

onMounted(async () => {
  normalizarCarrito()
  await cargarFormasPago()
  condicionesListas.value = true
  if (cart.items.length > 0) pedirPrecios()
})
</script>

<style scoped>
.cart-lista {
  container-type: inline-size;
  container-name: pedido-lista;
}

.pedido-cta {
  display: inline-flex;
  min-height: 48px;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-md);
  background: var(--color-primary-700);
  padding: 0 20px;
  font-size: 14px;
  font-weight: 900;
  color: var(--color-text-on-primary);
  box-shadow: var(--shadow-soft);
  transition: background-color 0.15s ease;
  cursor: pointer;
}

.pedido-cta:hover:not(:disabled) {
  background: var(--color-primary-800);
}

.pedido-cta:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.pedido-cta:focus-visible {
  outline: 2px solid var(--color-primary-600);
  outline-offset: 2px;
}

/* Encabezado compacto en celular: título y acción en una fila, sin descripción. */
@media (max-width: 767px) {
  .cart-header {
    padding: 10px 12px;
  }

  .cart-header :deep(.flex-col) {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .cart-header :deep(h1) {
    margin-top: 0;
    font-size: 20px;
    line-height: 1.2;
  }

  .cart-header :deep(p.mt-2) {
    display: none;
  }

  .cart-header :deep(.flex-wrap) {
    flex-wrap: nowrap;
  }
}

/* Condición de pago: doble ancho en escritorio; fila propia en contenedores angostos. */
.condiciones-panel {
  container-type: inline-size;
  container-name: condiciones;
}

@container condiciones (min-width: 900px) {
  .condiciones-grid {
    grid-template-columns: minmax(0, 1fr) minmax(0, 2fr) minmax(0, 1fr);
  }
}

/* Barra fija en celular y tablet: no tapa contenido (la página deja espacio). */
.cart-barra {
  position: fixed;
  inset-inline: 0;
  bottom: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  gap: 8px;
  border-top: 1px solid var(--color-border);
  background: var(--color-surface);
  padding: 10px 16px calc(10px + env(safe-area-inset-bottom));
  box-shadow: var(--shadow-sticky);
}

.cart-barra__fila {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.cart-barra__condiciones {
  display: flex;
  min-width: 0;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.2;
  color: var(--color-text-muted);
}

.cart-barra__condicion {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cart-barra__error {
  border-radius: var(--radius-md);
  background: #fef2f2;
  padding: 6px 10px;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.25;
  color: #991b1b;
}

/* Desde 1280 px el resumen vive al costado: la barra sobra. */
@media (min-width: 1280px) {
  .cart-barra {
    display: none;
  }
}
</style>
