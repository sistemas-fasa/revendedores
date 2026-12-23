<template>
  <section class="mx-auto w-full max-w-6xl space-y-6 p-4 sm:p-6">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold text-gray-900 sm:text-3xl">Pedidos</h1>
        <p class="mt-1 text-sm text-gray-600">Primero los que esperan atención; abajo el resto con filtros.</p>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <p class="text-sm text-gray-600" aria-live="polite">
          {{ horaActualizado ? `Actualizado ${horaActualizado}` : 'Sin actualizar' }}
        </p>
        <button
          type="button"
          class="min-h-11 rounded-lg bg-red-700 px-4 text-sm font-bold text-white hover:bg-red-800 disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2"
          :disabled="porAtenderCargando || enCursoCargando"
          @click="actualizarTodo"
        >Actualizar</button>
      </div>
    </header>

    <div class="rounded-lg border border-gray-200 bg-white p-3">
      <label for="buscar-pedidos" class="mb-1 block text-sm font-semibold text-gray-800">Buscar</label>
      <input
        id="buscar-pedidos"
        v-model="buscar"
        type="search"
        inputmode="search"
        placeholder="Número de pedido, cliente o usuario"
        class="min-h-11 w-full rounded-lg border border-gray-300 px-3 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        @input="programarBusqueda"
      >
      <p v-if="filtros.cliente" class="mt-2 flex flex-wrap items-center gap-2 text-sm text-gray-700">
        Filtrando por cliente <strong>#{{ filtros.cliente }}</strong>
        <button type="button" class="min-h-11 rounded-lg border border-gray-300 px-3 font-semibold hover:bg-gray-50" @click="quitarCliente">
          Quitar filtro
        </button>
      </p>
    </div>

    <p v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800" role="alert">
      {{ error }}
    </p>

    <section aria-labelledby="por-atender" aria-busy="porAtenderCargando">
      <h2 id="por-atender" class="flex items-center gap-2 text-xl font-bold text-gray-900">
        Por atender
        <span class="rounded-full bg-yellow-100 px-2 py-0.5 text-sm text-yellow-800">{{ porAtender.totalItems }}</span>
      </h2>
      <p v-if="porAtenderCargando" class="py-3 text-sm text-gray-600">Cargando pedidos por atender…</p>
      <p v-else-if="!porAtender.pedidos.length" class="py-3 text-sm text-gray-600">No hay pedidos por atender.</p>
      <ul v-else class="mt-3 space-y-3">
        <li v-for="pedido in porAtender.pedidos" :key="pedido.id">
          <PedidoFila
            :pedido="pedido"
            :abierto="expandido === pedido.id"
            :guardando="guardandoId === pedido.id"
            @abrir="alternar"
            @cambio-estado="cambiarEstado"
          />
          <PedidoDetalle
            v-if="expandido === pedido.id"
            :pedido="pedido"
            :enviando="enviando"
            @reenviar="reenviar"
            @nota-agregada="alAgregarNota"
          />
        </li>
      </ul>
      <PaginacionSimple
        :page="porAtender.page"
        :total-pages="porAtender.totalPages"
        :total-items="porAtender.totalItems"
        etiqueta="Páginas de pedidos por atender"
        @cambiar="cargarPorAtender"
      />
    </section>

    <section aria-labelledby="en-curso" aria-busy="enCursoCargando">
      <h2 id="en-curso" class="text-xl font-bold text-gray-900">En curso y anteriores</h2>
      <div class="mt-3 flex flex-wrap items-end gap-3 rounded-lg border border-gray-200 bg-white p-3">
        <label class="flex min-w-40 flex-col text-sm font-semibold text-gray-800">
          Estado
          <select
            v-model="filtros.estado"
            class="mt-1 min-h-11 rounded-lg border border-gray-300 bg-white px-2 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            @change="aplicarFiltros"
          >
            <option value="">Todos los estados</option>
            <option v-for="estado in ESTADOS_PEDIDO" :key="estado.value" :value="estado.value">{{ estado.label }}</option>
          </select>
        </label>
        <label class="flex flex-col text-sm font-semibold text-gray-800">
          Desde
          <input
            v-model="filtros.fechaDesde"
            type="date"
            class="mt-1 min-h-11 rounded-lg border border-gray-300 px-2 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            @change="aplicarFiltros"
          >
        </label>
        <label class="flex flex-col text-sm font-semibold text-gray-800">
          Hasta
          <input
            v-model="filtros.fechaHasta"
            type="date"
            class="mt-1 min-h-11 rounded-lg border border-gray-300 px-2 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            @change="aplicarFiltros"
          >
        </label>
      </div>

      <p v-if="enCursoCargando" class="py-3 text-sm text-gray-600">Cargando pedidos…</p>
      <p v-else-if="!enCurso.pedidos.length" class="py-3 text-sm text-gray-600">No hay pedidos con esos filtros.</p>
      <ul v-else class="mt-3 space-y-3">
        <li v-for="pedido in enCurso.pedidos" :key="pedido.id">
          <PedidoFila
            :pedido="pedido"
            :abierto="expandido === pedido.id"
            :guardando="guardandoId === pedido.id"
            @abrir="alternar"
            @cambio-estado="cambiarEstado"
          />
          <PedidoDetalle
            v-if="expandido === pedido.id"
            :pedido="pedido"
            :enviando="enviando"
            @reenviar="reenviar"
            @nota-agregada="alAgregarNota"
          />
        </li>
      </ul>
      <PaginacionSimple
        :page="enCurso.page"
        :total-pages="enCurso.totalPages"
        :total-items="enCurso.totalItems"
        etiqueta="Páginas de pedidos en curso y anteriores"
        @cambiar="cargarEnCurso"
      />
    </section>

    <div
      v-if="deshacer"
      class="fixed inset-x-3 bottom-3 z-40 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-gray-300 bg-white p-3 shadow-lg sm:left-auto sm:right-4 sm:w-96"
      role="status"
    >
      <p class="text-sm font-semibold text-gray-900">
        Pedido #{{ deshacer.pedido.id }} salió de “Por atender”.
      </p>
      <button
        type="button"
        class="min-h-11 rounded-lg border border-red-300 bg-red-50 px-4 text-sm font-bold text-red-800 hover:bg-red-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        @click="deshacerCambio"
      >Deshacer</button>
    </div>
  </section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Swal from 'sweetalert2'
import api from '@/services/api'
import Toast from '@/utils/toast'
import { ESTADOS_PEDIDO, ESTADOS_POR_ATENDER, armarParametrosPedidos, esPorAtender, estadosEnCurso, formatHora, textoEstado } from '@/utils/staff'
import PaginacionSimple from '@/components/staff/PaginacionSimple.vue'
import PedidoFila from '@/components/staff/PedidoFila.vue'
import PedidoDetalle from '@/components/staff/PedidoDetalle.vue'

const route = useRoute()
const porAtender = reactive({ pedidos: [], page: 1, totalPages: 1, totalItems: 0 })
const enCurso = reactive({ pedidos: [], page: 1, totalPages: 1, totalItems: 0 })
const porAtenderCargando = ref(false)
const enCursoCargando = ref(false)
const guardandoId = ref(null)
const enviando = ref('')
const error = ref('')
const horaActualizado = ref('')
const expandido = ref(null)
const deshacer = ref(null)
const buscar = ref('')
const filtros = reactive({
  estado: '',
  fechaDesde: '',
  fechaHasta: '',
  cliente: route.query.cliente ? String(route.query.cliente) : '',
})

let tokenPorAtender = 0
let tokenEnCurso = 0
let debounceBusqueda = null
let timerDeshacer = null

const mensajeError = (e, porDefecto) => e?.response?.data?.error || porDefecto

const cargarPorAtender = async (page = 1) => {
  const token = ++tokenPorAtender
  porAtenderCargando.value = true
  try {
    const { data } = await api.get('/api/staff/pedidos/', {
      params: armarParametrosPedidos({
        estado: ESTADOS_POR_ATENDER, buscar: buscar.value, cliente: filtros.cliente,
        page, pageSize: 20,
      }),
    })
    if (token !== tokenPorAtender) return // respuesta vieja: no pisa a la nueva
    porAtender.pedidos = data.results || []
    porAtender.page = data.pagination?.current_page || 1
    porAtender.totalPages = data.pagination?.total_pages || 1
    porAtender.totalItems = data.pagination?.total_items || 0
    error.value = ''
  } catch (e) {
    if (token !== tokenPorAtender) return
    error.value = mensajeError(e, 'No se pudieron cargar los pedidos por atender.')
  } finally {
    if (token === tokenPorAtender) porAtenderCargando.value = false
  }
}

const cargarEnCurso = async (page = 1) => {
  const token = ++tokenEnCurso
  enCursoCargando.value = true
  try {
    const { data } = await api.get('/api/staff/pedidos/', {
      params: armarParametrosPedidos({
        estado: filtros.estado || estadosEnCurso(),
        buscar: buscar.value,
        cliente: filtros.cliente,
        fechaDesde: filtros.fechaDesde,
        fechaHasta: filtros.fechaHasta,
        page,
        pageSize: 20,
      }),
    })
    if (token !== tokenEnCurso) return
    enCurso.pedidos = data.results || []
    enCurso.page = data.pagination?.current_page || 1
    enCurso.totalPages = data.pagination?.total_pages || 1
    enCurso.totalItems = data.pagination?.total_items || 0
  } catch (e) {
    if (token !== tokenEnCurso) return
    error.value = mensajeError(e, 'No se pudieron cargar los pedidos.')
  } finally {
    if (token === tokenEnCurso) enCursoCargando.value = false
  }
}

const actualizarTodo = async () => {
  await Promise.all([cargarPorAtender(1), cargarEnCurso(1)])
  horaActualizado.value = formatHora(new Date().toISOString())
}

const alAgregarNota = (pedido) => {
  pedido.notas_cantidad = (Number(pedido.notas_cantidad) || 0) + 1
}

const aplicarFiltros = () => cargarEnCurso(1)

const programarBusqueda = () => {
  // Invalida ya las respuestas en vuelo: no deben pisar la búsqueda nueva.
  tokenPorAtender += 1
  tokenEnCurso += 1
  clearTimeout(debounceBusqueda)
  debounceBusqueda = setTimeout(() => {
    cargarPorAtender(1)
    cargarEnCurso(1)
  }, 300)
}

const quitarCliente = () => {
  filtros.cliente = ''
  cargarPorAtender(1)
  cargarEnCurso(1)
}

const alternar = (pedido) => {
  expandido.value = expandido.value === pedido.id ? null : pedido.id
}

const mover = (origen, destino, pedido) => {
  origen.pedidos = origen.pedidos.filter((item) => item.id !== pedido.id)
  origen.totalItems = Math.max(0, origen.totalItems - 1)
  if (!destino.pedidos.some((item) => item.id === pedido.id)) {
    destino.pedidos = [pedido, ...destino.pedidos]
    destino.totalItems += 1
  }
}

const ofrecerDeshacer = (pedido, anterior) => {
  clearTimeout(timerDeshacer)
  deshacer.value = { pedido, anterior }
  timerDeshacer = setTimeout(() => { deshacer.value = null }, 6000)
}

const cambiarEstado = async ({ pedido, estado }) => {
  if (!estado || estado === pedido.estado) return
  if (estado === 'CANCELADO') {
    const resultado = await Swal.fire({
      icon: 'warning',
      title: '¿Cancelar el pedido?',
      text: `El pedido #${pedido.id} pasará a Cancelado.`,
      showCancelButton: true,
      confirmButtonText: 'Sí, cancelar',
      cancelButtonText: 'Volver',
      confirmButtonColor: '#b91c1c',
    })
    if (!resultado.isConfirmed) return
  }
  const anterior = pedido.estado
  guardandoId.value = pedido.id
  try {
    await api.patch(`/api/staff/pedidos/${pedido.id}/`, { estado })
    pedido.estado = estado
    Toast.show(`Pedido #${pedido.id}: ${textoEstado(estado)}`, 'success', 2500)
    if (esPorAtender(anterior) && !esPorAtender(estado)) {
      mover(porAtender, enCurso, pedido)
      ofrecerDeshacer(pedido, anterior)
    } else if (!esPorAtender(anterior) && esPorAtender(estado)) {
      mover(enCurso, porAtender, pedido)
    }
  } catch (e) {
    pedido.estado = anterior
    Toast.show(mensajeError(e, 'No se pudo cambiar el estado. Se mantuvo el anterior.'), 'error', 4000)
  } finally {
    guardandoId.value = null
  }
}

const deshacerCambio = async () => {
  const cambio = deshacer.value
  if (!cambio) return
  clearTimeout(timerDeshacer)
  deshacer.value = null
  const { pedido, anterior } = cambio
  const estabaEnCurso = enCurso.pedidos.some((item) => item.id === pedido.id)
  enCurso.pedidos = enCurso.pedidos.filter((item) => item.id !== pedido.id)
  if (estabaEnCurso) enCurso.totalItems = Math.max(0, enCurso.totalItems - 1)
  try {
    await api.patch(`/api/staff/pedidos/${pedido.id}/`, { estado: anterior })
    pedido.estado = anterior
    if (!porAtender.pedidos.some((item) => item.id === pedido.id)) {
      porAtender.pedidos = [pedido, ...porAtender.pedidos]
      porAtender.totalItems += 1
    }
    Toast.show('Cambio deshecho', 'success', 2000)
  } catch (e) {
    Toast.show(mensajeError(e, 'No se pudo deshacer el cambio.'), 'error', 4000)
    actualizarTodo()
  }
}

const reenviar = async ({ pedido, destino }) => {
  enviando.value = `${pedido.id}-${destino}`
  try {
    const { data } = await api.post(`/api/staff/pedidos/${pedido.id}/reenviar-email/`, { destino })
    const resultado = data.resultados?.[destino]
    if (resultado) {
      pedido[`email_${destino}_estado`] = resultado.estado
      pedido[`email_${destino}_ultimo_error`] = resultado.error || ''
    }
    if (resultado?.estado === 'ENVIADO') {
      Toast.show(`Correo a ${destino} reenviado`, 'success', 2500)
    } else {
      Toast.show(`No se pudo enviar el correo a ${destino}`, 'error', 4000)
    }
  } catch (e) {
    Toast.show(mensajeError(e, 'No se pudo reenviar el correo.'), 'error', 4000)
  } finally {
    enviando.value = ''
  }
}

watch(() => route.query.cliente, (valor) => {
  filtros.cliente = valor ? String(valor) : ''
  cargarPorAtender(1)
  cargarEnCurso(1)
})

onMounted(actualizarTodo)
onBeforeUnmount(() => {
  clearTimeout(debounceBusqueda)
  clearTimeout(timerDeshacer)
})
</script>
