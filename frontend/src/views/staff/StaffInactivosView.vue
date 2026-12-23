<template>
  <section class="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-6">
    <RouterLink
      to="/staff/clientes"
      class="inline-flex min-h-11 items-center rounded-lg text-sm font-semibold text-red-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
    >← Volver a Clientes</RouterLink>

    <header>
      <h1 class="text-2xl font-bold text-gray-900 sm:text-3xl">Sin ingresar hace tiempo</h1>
      <p class="mt-1 text-sm text-gray-600">Elegí a quién invitar a volver. Se manda un correo real a cada cliente.</p>
    </header>

    <div class="space-y-3 rounded-lg border border-gray-200 bg-white p-3">
      <div class="flex flex-wrap items-end gap-3">
        <label class="flex flex-col text-sm font-semibold text-gray-800">
          Días sin ingresar
          <select v-model.number="dias" class="mt-1 min-h-11 rounded-lg border border-gray-300 bg-white px-2 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500">
            <option v-for="opcion in DIAS_INACTIVOS" :key="opcion" :value="opcion">{{ opcion }} días</option>
          </select>
        </label>
        <label class="flex min-w-52 flex-1 flex-col text-sm font-semibold text-gray-800">
          Buscar
          <input
            v-model="search"
            type="search"
            inputmode="search"
            placeholder="Nombre, número, usuario o email"
            class="mt-1 min-h-11 w-full rounded-lg border border-gray-300 px-3 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
          >
        </label>
        <label class="flex min-h-11 items-center gap-2 text-sm font-semibold text-gray-800">
          <input v-model="soloConEmail" type="checkbox" class="h-5 w-5 rounded border-gray-300 text-red-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500">
          Solo con email
        </label>
      </div>
    </div>

    <p v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800" role="alert">{{ error }}</p>

    <section aria-labelledby="lista-inactivos" :aria-busy="cargando">
      <h2 id="lista-inactivos" class="text-xl font-bold text-gray-900">
        Inactivos
        <span v-if="pagina.totalItems" class="text-base font-semibold text-gray-600">({{ pagina.totalItems }})</span>
      </h2>

      <div class="mt-2 flex flex-wrap items-center gap-3 rounded-lg border border-gray-200 bg-white p-3">
        <label class="flex min-h-11 items-center gap-2 text-sm font-semibold text-gray-800">
          <input
            type="checkbox"
            class="h-5 w-5 rounded border-gray-300 text-red-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            :checked="todosElegibles"
            :disabled="enviando || !elegiblesPagina.length"
            @change="alternarTodos"
          >
          Elegir los de esta página
        </label>
        <button
          type="button"
          class="min-h-11 rounded-lg bg-red-700 px-4 text-sm font-bold text-white hover:bg-red-800 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2"
          :disabled="enviando || !seleccionados.size"
          @click="enviarReactivacion"
        >{{ enviando ? 'Enviando…' : `Invitar a volver (${seleccionados.size})` }}</button>
        <p v-if="seleccionados.size" class="text-sm text-gray-600">{{ seleccionados.size }} elegidos</p>
      </div>

      <p v-if="cargando" class="py-3 text-sm text-gray-600" aria-live="polite">Cargando clientes…</p>
      <p v-else-if="!pagina.items.length" class="py-3 text-sm text-gray-600">No hay clientes inactivos con esos filtros.</p>
      <ul v-else class="mt-3 space-y-2">
        <li v-for="cliente in pagina.items" :key="cliente.cliente_id" class="fila-inactivo">
          <input
            :id="`inactivo-${cliente.cliente_id}`"
            type="checkbox"
            class="fila-inactivo__check h-5 w-5 rounded border-gray-300 text-red-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            :checked="seleccionados.has(cliente.cliente_id)"
            :disabled="enviando || !puedeRecibir(cliente)"
            @change="alternar(cliente)"
          >
          <label :for="`inactivo-${cliente.cliente_id}`" class="fila-inactivo__datos">
            <span class="fila-inactivo__nombre">{{ cliente.nombre }}</span>
            <span class="fila-inactivo__dato">N° {{ cliente.numero_cliente }} · {{ cliente.username }}</span>
            <span class="fila-inactivo__dato">{{ cliente.email || 'Sin email' }}</span>
            <span class="fila-inactivo__dato">
              {{ cliente.nunca_ingreso ? 'Nunca ingresó' : `Último ingreso: ${formatDateTime(cliente.ultimo_ingreso)}` }}
              · {{ cliente.dias_inactivo }} días
            </span>
          </label>
          <span v-if="motivoNoElegible(cliente)" class="fila-inactivo__motivo">{{ motivoNoElegible(cliente) }}</span>
        </li>
      </ul>
      <PaginacionSimple
        :page="pagina.page"
        :total-pages="pagina.totalPages"
        :total-items="pagina.totalItems"
        etiqueta="Páginas de clientes inactivos"
        @cambiar="cargar"
      />
    </section>

    <section v-if="resultado" class="seccion" aria-labelledby="resultado-reactivacion">
      <h2 id="resultado-reactivacion" class="seccion__titulo">Resultado de la invitación</h2>
      <p class="text-sm font-semibold text-gray-900">
        Enviados: {{ resultado.enviados }} (cola {{ resultado.encolados }}, directo {{ resultado.enviados_smtp_directo }})
      </p>
      <template v-if="resultado.omitidos?.length">
        <h3 class="seccion__subtitulo">Omitidos ({{ resultado.omitidos.length }})</h3>
        <ul class="text-sm text-gray-700">
          <li v-for="(item, indice) in resultado.omitidos" :key="`omitido-${indice}`">
            N° {{ item.numero_cliente }}: {{ item.motivo }}
          </li>
        </ul>
      </template>
      <template v-if="resultado.errores?.length">
        <h3 class="seccion__subtitulo">Errores ({{ resultado.errores.length }})</h3>
        <ul class="text-sm font-semibold text-red-800">
          <li v-for="(item, indice) in resultado.errores" :key="`error-${indice}`">
            {{ item.numero_cliente || item.email }}: {{ item.error }}
          </li>
        </ul>
      </template>
    </section>

    <section class="seccion" aria-labelledby="quien-volvio">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 id="quien-volvio" class="seccion__titulo">Quién volvió</h2>
        <button type="button" class="boton-secundario" :disabled="cargandoReactivados" @click="cargarReactivados">
          {{ cargandoReactivados ? 'Cargando…' : 'Actualizar' }}
        </button>
      </div>
      <p v-if="errorReactivados" class="mt-2 text-sm font-semibold text-red-700" role="alert">{{ errorReactivados }}</p>
      <p v-else-if="!reactivados" class="mt-2 text-sm text-gray-600">Abrí esta sección para ver quién volvió.</p>
      <template v-else>
        <p class="mt-2 text-sm text-gray-600">
          Campaña {{ reactivados.campaign || 'sin campaña' }} · Abrieron {{ reactivados.resumen?.abrieron ?? reactivados.results?.length ?? 0 }} · Volvieron {{ reactivados.resumen?.volvieron ?? 0 }}
        </p>
        <p v-if="!reactivados.results?.length" class="mt-2 text-sm text-gray-600">Todavía no hay aperturas de campañas de reactivación.</p>
        <ul v-else class="mt-2 space-y-2">
          <li v-for="fila in reactivados.results" :key="fila.email" class="fila-inactivo">
            <input
              :id="`reactivado-${fila.email}`"
              type="checkbox"
              class="h-5 w-5 rounded border-gray-300 text-red-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
              :checked="seleccionGuia.has(fila.cliente_id)"
              :disabled="enviandoGuia || !puedeRecibirGuia(fila)"
              @change="alternarGuia(fila)"
            >
            <label :for="`reactivado-${fila.email}`" class="fila-inactivo__datos">
              <span class="fila-inactivo__nombre">{{ fila.nombre || fila.username || fila.email }}</span>
              <span class="fila-inactivo__dato">{{ fila.email }} · N° {{ fila.numero_cliente || '—' }}</span>
              <span class="fila-inactivo__dato">{{ fila.volvio ? `Volvió: ${formatDateTime(fila.primer_regreso)}` : 'Abrió el correo, todavía no volvió' }}</span>
            </label>
            <span v-if="motivoNoElegibleGuia(fila)" class="fila-inactivo__motivo">{{ motivoNoElegibleGuia(fila) }}</span>
          </li>
        </ul>
        <div class="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            class="min-h-11 rounded-lg bg-red-700 px-4 text-sm font-bold text-white hover:bg-red-800 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2"
            :disabled="enviandoGuia || !seleccionGuia.size"
            @click="enviarGuia"
          >{{ enviandoGuia ? 'Enviando…' : `Enviar guía de vuelta (${seleccionGuia.size})` }}</button>
          <p class="text-sm text-gray-600">Máximo 100 por envío.</p>
        </div>
        <div v-if="resultadoGuia" class="mt-2 text-sm text-gray-800">
          <p class="font-semibold">Guía enviada: {{ resultadoGuia.enviados }} (cola {{ resultadoGuia.encolados }}, directo {{ resultadoGuia.enviados_smtp_directo }}).</p>
          <p v-if="resultadoGuia.errores?.length" class="font-semibold text-red-800">{{ resultadoGuia.errores.length }} con error.</p>
        </div>
      </template>
    </section>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import Swal from 'sweetalert2'
import api from '@/services/api'
import Toast from '@/utils/toast'
import {
  DIAS_INACTIVOS,
  MAXIMO_GUIA,
  MAXIMO_REACTIVACION,
  agregarASeleccion,
  armarCuerpoEnvio,
  armarParametrosInactivos,
  formatDateTime,
  motivoNoElegible,
  motivoNoElegibleGuia,
  puedeRecibirCorreo,
  puedeRecibirGuia,
} from '@/utils/staff'
import PaginacionSimple from '@/components/staff/PaginacionSimple.vue'

const dias = ref(30)
const search = ref('')
const soloConEmail = ref(true)
const pagina = reactive({ items: [], page: 1, totalPages: 1, totalItems: 0 })
const cargando = ref(false)
const error = ref('')
const seleccionados = ref(new Set())
const enviando = ref(false)
const resultado = ref(null)

const reactivados = ref(null)
const cargandoReactivados = ref(false)
const errorReactivados = ref('')
const seleccionGuia = ref(new Set())
const enviandoGuia = ref(false)
const resultadoGuia = ref(null)

let tokenLista = 0
let tokenReactivados = 0
let debounceBusqueda = null

const elegiblesPagina = computed(() => pagina.items.filter(puedeRecibir))
const todosElegibles = computed(() =>
  elegiblesPagina.value.length > 0 && elegiblesPagina.value.every((c) => seleccionados.value.has(c.cliente_id)))

const puedeRecibir = (cliente) => puedeRecibirCorreo(cliente)

const cargar = async (page = 1) => {
  const token = ++tokenLista
  cargando.value = true
  error.value = ''
  try {
    const { data } = await api.get('/api/staff/clientes/inactivos/', {
      params: armarParametrosInactivos({
        dias: dias.value,
        search: search.value,
        soloConEmail: soloConEmail.value,
        page,
        pageSize: 20,
      }),
    })
    if (token !== tokenLista) return // una respuesta vieja no pisa a la nueva
    pagina.items = data.results || []
    pagina.page = data.pagination?.current_page || 1
    pagina.totalPages = data.pagination?.total_pages || 1
    pagina.totalItems = data.pagination?.total_items || 0
  } catch (e) {
    if (token !== tokenLista) return
    error.value = e?.response?.data?.error || 'No se pudieron cargar los clientes inactivos.'
  } finally {
    if (token === tokenLista) cargando.value = false
  }
}

const avisarMaximo = (maximo) => Toast.show(`Máximo ${maximo} clientes por envío`, 'error', 3000)

const alternar = (cliente) => {
  if (enviando.value || !puedeRecibir(cliente)) return
  const nueva = new Set(seleccionados.value)
  if (nueva.has(cliente.cliente_id)) {
    nueva.delete(cliente.cliente_id)
    seleccionados.value = nueva
    return
  }
  const { seleccion, bloqueados } = agregarASeleccion(nueva, [cliente.cliente_id], MAXIMO_REACTIVACION)
  seleccionados.value = seleccion
  if (bloqueados) avisarMaximo(MAXIMO_REACTIVACION)
}

const alternarTodos = () => {
  if (enviando.value) return
  if (todosElegibles.value) {
    const nueva = new Set(seleccionados.value)
    elegiblesPagina.value.forEach((c) => nueva.delete(c.cliente_id))
    seleccionados.value = nueva
    return
  }
  const { seleccion, bloqueados } = agregarASeleccion(seleccionados.value, elegiblesPagina.value.map((c) => c.cliente_id), MAXIMO_REACTIVACION)
  seleccionados.value = seleccion
  if (bloqueados) avisarMaximo(MAXIMO_REACTIVACION)
}

const enviarReactivacion = async () => {
  if (enviando.value || !seleccionados.value.size) return
  const cantidad = seleccionados.value.size
  const confirmacion = await Swal.fire({
    icon: 'warning',
    title: '¿Invitar a volver?',
    text: `Se envía un correo real a ${cantidad} ${cantidad === 1 ? 'cliente' : 'clientes'}.`,
    showCancelButton: true,
    confirmButtonText: 'Sí, enviar',
    cancelButtonText: 'Cancelar',
    confirmButtonColor: '#b91c1c',
  })
  if (!confirmacion.isConfirmed) return

  enviando.value = true // sin reintento automático
  resultado.value = null
  try {
    const { data } = await api.post('/api/staff/clientes/inactivos/enviar/', armarCuerpoEnvio([...seleccionados.value], dias.value))
    resultado.value = {
      ...data,
      enviados: (data.encolados || 0) + (data.enviados_smtp_directo || 0),
    }
    seleccionados.value = new Set()
    Toast.show('Invitación procesada', 'success', 2500)
  } catch (e) {
    error.value = e?.response?.data?.error || 'No se pudo enviar la invitación.'
  } finally {
    enviando.value = false
  }
}

const cargarReactivados = async () => {
  const token = ++tokenReactivados
  cargandoReactivados.value = true
  errorReactivados.value = ''
  try {
    const { data } = await api.get('/api/staff/clientes/reactivados/')
    if (token !== tokenReactivados) return
    reactivados.value = data
  } catch (e) {
    if (token !== tokenReactivados) return
    errorReactivados.value = e?.response?.data?.error || 'No se pudo cargar quién volvió.'
  } finally {
    if (token === tokenReactivados) cargandoReactivados.value = false
  }
}

const alternarGuia = (fila) => {
  if (enviandoGuia.value || !puedeRecibirGuia(fila)) return
  const nueva = new Set(seleccionGuia.value)
  if (nueva.has(fila.cliente_id)) {
    nueva.delete(fila.cliente_id)
    seleccionGuia.value = nueva
    return
  }
  const { seleccion, bloqueados } = agregarASeleccion(nueva, [fila.cliente_id], MAXIMO_GUIA)
  seleccionGuia.value = seleccion
  if (bloqueados) avisarMaximo(MAXIMO_GUIA)
}

const enviarGuia = async () => {
  if (enviandoGuia.value || !seleccionGuia.value.size) return
  const cantidad = seleccionGuia.value.size
  const confirmacion = await Swal.fire({
    icon: 'warning',
    title: '¿Enviar la guía de vuelta?',
    text: `Se envía un correo real a ${cantidad} ${cantidad === 1 ? 'cliente' : 'clientes'}.`,
    showCancelButton: true,
    confirmButtonText: 'Sí, enviar',
    cancelButtonText: 'Cancelar',
    confirmButtonColor: '#b91c1c',
  })
  if (!confirmacion.isConfirmed) return

  enviandoGuia.value = true
  resultadoGuia.value = null
  try {
    const { data } = await api.post(
      '/api/staff/clientes/reactivados/enviar-guia/',
      armarCuerpoEnvio([...seleccionGuia.value]),
    )
    resultadoGuia.value = {
      ...data,
      enviados: (data.encolados || 0) + (data.enviados_smtp_directo || 0),
    }
    seleccionGuia.value = new Set()
    Toast.show('Guía procesada', 'success', 2500)
  } catch (e) {
    Toast.show(e?.response?.data?.error || 'No se pudo enviar la guía.', 'error', 4000)
  } finally {
    enviandoGuia.value = false
  }
}

// Cambiar un filtro vacía la selección: no se envía a quien ya no se ve.
// Cambiar de página no la toca (PaginacionSimple llama a cargar).
watch([dias, soloConEmail], () => { seleccionados.value = new Set(); cargar(1) })

watch(search, () => {
  seleccionados.value = new Set()
  tokenLista += 1 // invalida la respuesta en vuelo
  clearTimeout(debounceBusqueda)
  debounceBusqueda = setTimeout(() => cargar(1), 350)
})

onMounted(() => {
  cargar(1)
  cargarReactivados()
})

onBeforeUnmount(() => clearTimeout(debounceBusqueda))
</script>

<style scoped>
.seccion { border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); padding: 14px 16px; }
.seccion__titulo { font-size: 18px; font-weight: 800; color: var(--color-text); }
.seccion__subtitulo { margin-top: 8px; font-size: 14px; font-weight: 800; color: var(--color-text); }
.boton-secundario { min-height: 44px; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); padding: 0 14px; font-size: 14px; font-weight: 700; color: var(--color-text); }
.boton-secundario:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }
.fila-inactivo { display: grid; grid-template-columns: 32px minmax(0, 1fr) auto; align-items: center; gap: 8px; padding: 8px 10px; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); }
.fila-inactivo__datos { display: flex; flex-wrap: wrap; gap: 2px 10px; align-items: baseline; min-height: 44px; align-content: center; cursor: pointer; }
.fila-inactivo__nombre { font-weight: 700; color: var(--color-text); overflow-wrap: anywhere; }
.fila-inactivo__dato { font-size: 13px; color: var(--color-text-muted); overflow-wrap: anywhere; }
.fila-inactivo__motivo { font-size: 12px; font-weight: 700; color: var(--color-warning-strong); text-align: right; }
</style>
