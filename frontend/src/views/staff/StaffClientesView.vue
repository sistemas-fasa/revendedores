<template>
  <section class="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-6">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold text-gray-900 sm:text-3xl">Clientes</h1>
        <p class="mt-1 text-sm text-gray-600">Buscá, revisá la ficha o dá de alta un cliente.</p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <RouterLink
          to="/staff/clientes/inactivos"
          class="min-h-11 inline-flex items-center rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        >Sin ingresar hace tiempo</RouterLink>
        <button
          type="button"
          class="min-h-11 rounded-lg bg-red-700 px-4 text-sm font-bold text-white hover:bg-red-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2"
          @click="abrirNuevo"
        >Nuevo cliente</button>
      </div>
    </header>

    <div class="rounded-lg border border-gray-200 bg-white p-3">
      <label for="buscar-clientes" class="mb-1 block text-sm font-semibold text-gray-800">Buscar</label>
      <input
        id="buscar-clientes"
        v-model="buscar"
        type="search"
        inputmode="search"
        placeholder="Nombre, número, usuario o email"
        class="min-h-11 w-full rounded-lg border border-gray-300 px-3 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
      >
      <div class="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Filtrar por estado">
        <button
          v-for="opcion in opcionesEstado"
          :key="opcion.valor"
          type="button"
          class="min-h-11 rounded-full border px-4 text-sm font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
          :class="activos === opcion.valor
            ? 'border-red-300 bg-red-50 text-red-800'
            : 'border-gray-300 bg-white text-gray-700 hover:bg-gray-50'"
          :aria-pressed="activos === opcion.valor ? 'true' : 'false'"
          @click="activos = opcion.valor"
        >{{ opcion.etiqueta }}</button>
      </div>
    </div>

    <p v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800" role="alert">
      {{ error }}
    </p>

    <section aria-labelledby="lista-clientes" :aria-busy="cargando">
      <h2 id="lista-clientes" class="text-xl font-bold text-gray-900">
        Resultados
        <span v-if="pagina.totalItems" class="text-base font-semibold text-gray-600">({{ pagina.totalItems }})</span>
      </h2>
      <p v-if="cargando" class="py-3 text-sm text-gray-600" aria-live="polite">Cargando clientes…</p>
      <p v-else-if="!pagina.items.length" class="py-3 text-sm text-gray-600">No hay clientes con esos filtros.</p>
      <ul v-else class="mt-3 space-y-2">
        <li v-for="cliente in pagina.items" :key="cliente.id">
          <RouterLink
            :to="`/staff/clientes/${cliente.id}`"
            class="fila-cliente"
          >
            <span class="fila-cliente__nombre">{{ cliente.nombre }}</span>
            <span class="fila-cliente__dato">N° {{ cliente.numero_cliente }}</span>
            <span class="fila-cliente__dato">{{ cliente.username }}</span>
            <span class="fila-cliente__dato">{{ cliente.localidad || 'Sin localidad' }}</span>
            <span class="fila-cliente__dato">Último ingreso: {{ cliente.ultimo_ingreso ? formatDateTime(cliente.ultimo_ingreso) : 'Nunca' }}</span>
            <span
              class="fila-cliente__estado"
              :class="cliente.is_active
                ? 'border-green-200 bg-green-100 text-green-800'
                : 'border-gray-300 bg-gray-100 text-gray-700'"
            >{{ cliente.is_active ? 'Activo' : 'Inactivo' }}</span>
          </RouterLink>
        </li>
      </ul>
      <PaginacionSimple
        :page="pagina.page"
        :total-pages="pagina.totalPages"
        :total-items="pagina.totalItems"
        etiqueta="Páginas de clientes"
        @cambiar="cargar"
      />
    </section>

    <ClienteForm
      :abierto="formAbierto"
      :cliente="clienteEditando"
      @cerrar="cerrarForm"
      @guardado="alGuardado"
    />
  </section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { armarParametrosClientes, formatDateTime } from '@/utils/staff'
import PaginacionSimple from '@/components/staff/PaginacionSimple.vue'
import ClienteForm from '@/components/staff/ClienteForm.vue'

const router = useRouter()
const buscar = ref('')
const activos = ref('todos')
const cargando = ref(false)
const error = ref('')
const pagina = reactive({ items: [], page: 1, totalPages: 1, totalItems: 0 })
const formAbierto = ref(false)
const clienteEditando = ref(null)
const opcionesEstado = [
  { valor: 'activos', etiqueta: 'Activos' },
  { valor: 'inactivos', etiqueta: 'Inactivos' },
  { valor: 'todos', etiqueta: 'Todos' },
]

let tokenActual = 0
let controlador = null
let debounceBusqueda = null

const cargar = async (page = 1) => {
  controlador?.abort() // cancela la solicitud anterior
  controlador = new AbortController()
  const token = ++tokenActual
  cargando.value = true
  try {
    const { data } = await api.get('/api/staff/clientes/', {
      params: armarParametrosClientes({
        buscar: buscar.value,
        activos: activos.value === 'todos' ? undefined : activos.value === 'activos',
        page,
        pageSize: 20,
      }),
      signal: controlador.signal,
    })
    if (token !== tokenActual) return // una respuesta vieja no pisa a la nueva
    pagina.items = data.results || []
    pagina.page = data.pagination?.current_page || 1
    pagina.totalPages = data.pagination?.total_pages || 1
    pagina.totalItems = data.pagination?.total_items || 0
    error.value = ''
  } catch (e) {
    if (token !== tokenActual || e?.code === 'ERR_CANCELED') return
    error.value = e?.response?.data?.error || 'No se pudieron cargar los clientes.'
  } finally {
    if (token === tokenActual) cargando.value = false
  }
}

watch(buscar, () => {
  // Invalida ya la respuesta en vuelo: no debe pisar la búsqueda nueva.
  controlador?.abort()
  tokenActual += 1
  clearTimeout(debounceBusqueda)
  debounceBusqueda = setTimeout(() => cargar(1), 350)
})

watch(activos, () => cargar(1))

const abrirNuevo = () => {
  clienteEditando.value = null
  formAbierto.value = true
}

const cerrarForm = () => {
  formAbierto.value = false
  clienteEditando.value = null
}

const alGuardado = ({ id, creado }) => {
  cerrarForm()
  if (creado) {
    router.push(`/staff/clientes/${id}`)
  } else {
    cargar(pagina.page)
  }
}

onBeforeUnmount(() => {
  clearTimeout(debounceBusqueda)
  controlador?.abort()
})

onMounted(() => cargar(1))
</script>

<style scoped>
.fila-cliente {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 4px 12px;
  align-items: center;
  min-height: 44px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  text-decoration: none;
}
.fila-cliente:hover { background: var(--color-table-row-hover); }
.fila-cliente:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }
.fila-cliente__nombre { font-weight: 700; overflow-wrap: anywhere; }
.fila-cliente__dato { font-size: 13px; color: var(--color-text-muted); overflow-wrap: anywhere; }
.fila-cliente__estado { grid-column: 2; grid-row: 1; justify-self: end; border: 1px solid; border-radius: 999px; padding: 2px 10px; font-size: 12px; font-weight: 700; white-space: nowrap; }

@media (min-width: 900px) {
  .fila-cliente {
    grid-template-columns: minmax(0, 1.4fr) 90px 120px 140px 160px 90px;
  }
  .fila-cliente__estado { grid-column: auto; grid-row: auto; }
}
</style>
