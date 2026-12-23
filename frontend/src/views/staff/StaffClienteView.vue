<template>
  <section class="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-6">
    <RouterLink
      to="/staff/clientes"
      class="inline-flex min-h-11 items-center gap-1 rounded-lg text-sm font-semibold text-red-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
    >← Volver a Clientes</RouterLink>

    <p v-if="clienteCargando" class="text-sm text-gray-600" aria-live="polite">Cargando ficha…</p>
    <p v-else-if="clienteError" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800" role="alert">
      {{ clienteError }}
    </p>

    <template v-else-if="cliente">
      <header class="rounded-lg border border-gray-200 bg-white p-4">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div class="min-w-0">
            <h1 class="text-2xl font-bold text-gray-900 sm:text-3xl">{{ cliente.nombre }}</h1>
            <p class="mt-1 text-sm text-gray-600">
              N° {{ cliente.numero_cliente }} · {{ cliente.username }} ·
              Último ingreso: {{ cliente.ultimo_ingreso ? formatDateTime(cliente.ultimo_ingreso) : 'Nunca' }}
            </p>
            <span
              class="mt-2 inline-block rounded-full border px-3 py-0.5 text-xs font-bold"
              :class="cliente.is_active
                ? 'border-green-200 bg-green-100 text-green-800'
                : 'border-gray-300 bg-gray-100 text-gray-700'"
            >{{ cliente.is_active ? 'Activo' : 'Inactivo' }}</span>
          </div>
          <div class="flex flex-wrap gap-2">
            <button type="button" class="boton" @click="formAbierto = true">Editar datos</button>
            <button
              type="button"
              class="boton"
              :class="cliente.is_active ? 'boton--peligro' : 'boton--principal'"
              :disabled="esUnoMismo || guardandoEstado"
              :title="esUnoMismo ? 'No podés desactivar tu propio usuario.' : undefined"
              @click="cambiarEstadoCliente"
            >{{ cliente.is_active ? 'Desactivar' : 'Activar' }}</button>
          </div>
        </div>
      </header>

      <section class="seccion" aria-labelledby="ficha-datos">
        <h2 id="ficha-datos" class="seccion__titulo">Datos</h2>
        <div class="seccion__cuerpo">
          <dl class="datos">
            <div><dt>Email</dt><dd>{{ cliente.email || '—' }}</dd></div>
            <div><dt>Localidad</dt><dd>{{ cliente.localidad?.nombre || '—' }}</dd></div>
            <div><dt>Condición de pago</dt><dd>{{ cliente.condicion_pago?.nombre || '—' }}</dd></div>
            <div><dt>Lista de precio</dt><dd>{{ cliente.lista_precio }}</dd></div>
            <div><dt>Tipo IVA</dt><dd>{{ cliente.tipo_responsable_iva_display }}</dd></div>
            <div><dt>CUIT</dt><dd>{{ cliente.cuit || '—' }}</dd></div>
            <div><dt>Dirección</dt><dd>{{ cliente.direccion || '—' }}</dd></div>
            <div><dt>WhatsApp</dt><dd>{{ cliente.whatsapp || '—' }} {{ cliente.whatsapp_verificado ? '· verificado' : '' }}</dd></div>
            <div><dt>Puede descargar la lista</dt><dd>{{ cliente.puede_descargar_lista ? 'Sí' : 'No' }}</dd></div>
            <div><dt>Usuario de staff</dt><dd>{{ cliente.is_staff ? 'Sí' : 'No' }}</dd></div>
          </dl>
          <div class="mt-4">
            <h3 class="text-sm font-bold text-gray-800">Bonificaciones</h3>
            <ul v-if="cliente.bonificaciones?.length" class="mt-1 space-y-1">
              <li v-for="bonif in cliente.bonificaciones" :key="bonif.id" class="text-sm text-gray-700">
                Rango {{ bonif.desde_articulo }} → {{ bonif.hasta_articulo }}: <strong>{{ bonif.bonificacion }}%</strong>
              </li>
            </ul>
            <p v-else class="text-sm text-gray-600">Sin bonificaciones.</p>
          </div>
        </div>
      </section>

      <section class="seccion" aria-labelledby="ficha-pedidos">
        <div class="seccion__cabecera">
          <h2 id="ficha-pedidos" class="seccion__titulo">Pedidos</h2>
          <RouterLink
            :to="{ path: '/staff/pedidos', query: { cliente: id } }"
            class="min-h-11 inline-flex items-center rounded-lg text-sm font-semibold text-red-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
          >Ver todos los pedidos</RouterLink>
        </div>
        <div class="seccion__cuerpo">
          <p v-if="pedidosError" class="text-sm font-semibold text-red-700" role="alert">{{ pedidosError }}</p>
          <p v-else-if="pedidosCargando && !pedidos.length" class="text-sm text-gray-600">Cargando pedidos…</p>
          <p v-else-if="!pedidos.length" class="text-sm text-gray-600">Sin pedidos.</p>
          <ul v-else class="divide-y divide-gray-200">
            <li v-for="pedido in pedidos" :key="pedido.id" class="fila-pedido text-sm">
              <span class="fila-pedido__numero font-semibold text-gray-900">#{{ pedido.id }}</span>
              <span class="fila-pedido__fecha text-gray-600">{{ formatDateTime(pedido.fecha_creacion) }}</span>
              <span class="fila-pedido__estado rounded-full border px-2 py-0.5 text-xs font-bold" :class="claseEstado(pedido.estado)">{{ textoEstado(pedido.estado) }}</span>
              <span class="fila-pedido__total font-semibold text-gray-900">$ {{ formatearMoneda(pedido.total) }}</span>
              <span v-if="textoCantidadNotas(pedido.notas_cantidad)" class="fila-pedido__notas">{{ textoCantidadNotas(pedido.notas_cantidad) }}</span>
            </li>
          </ul>
        </div>
      </section>

      <section class="seccion" aria-labelledby="ficha-actividad">
        <h2 id="ficha-actividad" class="seccion__titulo">Actividad</h2>
        <div class="seccion__cuerpo">
          <div class="flex flex-wrap gap-2" role="group" aria-label="Filtrar actividad">
            <button
              v-for="opcion in filtrosActividad"
              :key="opcion.valor"
              type="button"
              class="min-h-11 rounded-full border px-4 text-sm font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
              :class="actividadFiltro === opcion.valor
                ? 'border-red-300 bg-red-50 text-red-800'
                : 'border-gray-300 bg-white text-gray-700 hover:bg-gray-50'"
              :aria-pressed="actividadFiltro === opcion.valor ? 'true' : 'false'"
              @click="cambiarFiltroActividad(opcion.valor)"
            >{{ opcion.etiqueta }}</button>
          </div>
          <ActividadLista
            class="mt-3"
            :grupos="gruposActividad"
            :cargando="actividadCargando"
            :error="actividadError"
            :hay-mas="Boolean(actividadSiguiente)"
            @ver-mas="cargarActividad(false)"
          />
        </div>
      </section>

      <ClienteForm
        :abierto="formAbierto"
        :cliente="cliente"
        @cerrar="formAbierto = false"
        @guardado="alGuardado"
      />
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Swal from 'sweetalert2'
import api from '@/services/api'
import Toast from '@/utils/toast'
import { useAuthStore } from '@/stores/auth'
import { agruparActividadPorDia, armarParametrosActividad, claseEstado, formatDateTime, formatearMoneda, textoCantidadNotas, textoEstado } from '@/utils/staff'
import ActividadLista from '@/components/staff/ActividadLista.vue'
import ClienteForm from '@/components/staff/ClienteForm.vue'

const route = useRoute()
const auth = useAuthStore()
const id = computed(() => route.params.id)

const cliente = ref(null)
const clienteCargando = ref(false)
const clienteError = ref('')
const pedidos = ref([])
const pedidosCargando = ref(false)
const pedidosError = ref('')
const actividad = ref([])
const actividadSiguiente = ref(null)
const actividadCargando = ref(false)
const actividadError = ref('')
const actividadFiltro = ref('todo')
const formAbierto = ref(false)
const guardandoEstado = ref(false)
const filtrosActividad = [
  { valor: 'todo', etiqueta: 'Todo' },
  { valor: 'ingresos', etiqueta: 'Ingresos' },
  { valor: 'vio', etiqueta: 'Qué vio' },
  { valor: 'descargas', etiqueta: 'Descargas' },
]

let tokenCliente = 0
let tokenPedidos = 0
let tokenActividad = 0

const esUnoMismo = computed(() => Boolean(cliente.value?.username) && cliente.value.username === auth.user?.username)
const gruposActividad = computed(() => agruparActividadPorDia(actividad.value))

const cargarCliente = async () => {
  const token = ++tokenCliente
  clienteCargando.value = true
  clienteError.value = ''
  try {
    const { data } = await api.get(`/api/staff/clientes/${id.value}/`)
    if (token !== tokenCliente) return
    cliente.value = data
  } catch (e) {
    if (token !== tokenCliente) return
    cliente.value = null
    clienteError.value = e?.response?.status === 404
      ? 'El cliente no existe o fue eliminado.'
      : (e?.response?.data?.error || 'No se pudo cargar la ficha del cliente.')
  } finally {
    if (token === tokenCliente) clienteCargando.value = false
  }
}

const cargarPedidos = async () => {
  const token = ++tokenPedidos
  pedidosCargando.value = true
  pedidosError.value = ''
  try {
    const { data } = await api.get('/api/staff/pedidos/', {
      params: { cliente: id.value, page_size: 5 },
    })
    if (token !== tokenPedidos) return
    pedidos.value = data.results || []
  } catch (e) {
    if (token !== tokenPedidos) return
    pedidosError.value = e?.response?.data?.error || 'No se pudieron cargar los pedidos.'
  } finally {
    if (token === tokenPedidos) pedidosCargando.value = false
  }
}

const tipoActividad = () => ({ ingresos: 'ingreso', vio: 'visto', descargas: 'descarga' }[actividadFiltro.value])

const cargarActividad = async (reiniciar = true) => {
  if (!reiniciar && !actividadSiguiente.value) return
  const token = ++tokenActividad
  if (reiniciar) {
    actividad.value = []
    actividadSiguiente.value = null
  }
  actividadCargando.value = true
  actividadError.value = ''
  try {
    const { data } = await api.get(`/api/staff/clientes/${id.value}/actividad/`, {
      params: armarParametrosActividad({
        tipo: tipoActividad(),
        antesDe: reiniciar ? undefined : actividadSiguiente.value,
        limite: 30,
      }),
    })
    if (token !== tokenActividad) return
    actividad.value = reiniciar ? (data.results || []) : [...actividad.value, ...(data.results || [])]
    actividadSiguiente.value = data.siguiente || null
  } catch (e) {
    if (token !== tokenActividad) return
    actividadError.value = e?.response?.data?.error || 'No se pudo cargar la actividad.'
  } finally {
    if (token === tokenActividad) actividadCargando.value = false
  }
}

const cambiarFiltroActividad = (valor) => {
  if (actividadFiltro.value === valor) return
  actividadFiltro.value = valor
  cargarActividad(true)
}

const cambiarEstadoCliente = async () => {
  if (!cliente.value || esUnoMismo.value) return
  const desactivar = cliente.value.is_active
  const resultado = await Swal.fire({
    icon: desactivar ? 'warning' : 'question',
    title: desactivar ? '¿Desactivar cliente?' : '¿Activar cliente?',
    text: desactivar
      ? `${cliente.value.nombre} no podrá ingresar al portal.`
      : `${cliente.value.nombre} podrá volver a ingresar al portal.`,
    showCancelButton: true,
    confirmButtonText: desactivar ? 'Sí, desactivar' : 'Sí, activar',
    cancelButtonText: 'Cancelar',
    confirmButtonColor: desactivar ? '#b91c1c' : '#047857',
  })
  if (!resultado.isConfirmed) return
  guardandoEstado.value = true
  try {
    if (desactivar) {
      await api.delete(`/api/staff/clientes/${id.value}/`)
    } else {
      await api.put(`/api/staff/clientes/${id.value}/`, { is_active: true })
    }
    cliente.value.is_active = !desactivar
    Toast.show(desactivar ? 'Cliente desactivado' : 'Cliente activado', 'success', 2500)
  } catch (e) {
    Toast.show(e?.response?.data?.error || 'No se pudo cambiar el estado.', 'error', 4000)
  } finally {
    guardandoEstado.value = false
  }
}

const alGuardado = () => {
  formAbierto.value = false
  Toast.show('Datos guardados', 'success', 2500)
  cargarCliente()
}

const cargarFicha = () => {
  cargarCliente()
  cargarPedidos()
  cargarActividad(true)
}

watch(id, cargarFicha)
onMounted(cargarFicha)
</script>

<style scoped>
.boton { min-height: 44px; border-radius: var(--radius-md); border: 1px solid var(--color-border); background: var(--color-surface); padding: 0 14px; font-size: 14px; font-weight: 700; color: var(--color-text); }
.boton:hover:not(:disabled) { background: var(--color-surface-muted); }
.boton:disabled { opacity: 0.5; cursor: not-allowed; }
.boton:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }
.boton--principal { border-color: transparent; background: var(--color-primary-700); color: var(--color-text-on-primary); }
.boton--peligro { border-color: var(--color-danger-border); background: var(--color-danger-soft); color: var(--color-danger-strong); }
.seccion { border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); }
.seccion__cabecera { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 12px 16px; border-bottom: 1px solid var(--color-border); }
.seccion__titulo { padding: 12px 16px 0; font-size: 18px; font-weight: 800; color: var(--color-text); }
.seccion__cabecera .seccion__titulo { padding: 0; }
.seccion__cuerpo { padding: 12px 16px 16px; }
.datos { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
.datos dt { font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--color-text-muted); }
.datos dd { font-size: 14px; font-weight: 600; color: var(--color-text); overflow-wrap: anywhere; }
.fila-pedido { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 4px 12px; padding: 8px 0; }
.fila-pedido__estado { justify-self: start; white-space: nowrap; }
.fila-pedido__total { justify-self: end; }
.fila-pedido__notas { justify-self: start; border: 1px solid var(--color-blue-200); border-radius: 999px; padding: 0 8px; font-size: 11px; font-weight: 700; color: var(--color-blue-800); background: var(--color-blue-100); white-space: nowrap; }

@media (min-width: 640px) {
  .fila-pedido { grid-template-columns: 80px 170px 190px minmax(0, 1fr); }
}
</style>
