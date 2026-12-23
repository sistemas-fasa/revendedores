<template>
  <section class="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-6">
    <header>
      <h1 class="text-2xl font-bold text-gray-900 sm:text-3xl">Actividad</h1>
      <p class="mt-1 text-sm text-gray-600">Todo lo que hicieron los clientes, por día y por tipo.</p>
    </header>

    <div class="space-y-3 rounded-lg border border-gray-200 bg-white p-3">
      <div class="flex flex-wrap items-center gap-2">
        <button type="button" class="boton-flecha" aria-label="Día anterior" @click="moverDia(-1)">←</button>
        <label class="flex items-center gap-2 text-sm font-semibold text-gray-800">
          <span class="sr-only">Día</span>
          <input
            v-model="dia"
            type="date"
            class="min-h-11 rounded-lg border border-gray-300 px-2 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
          >
        </label>
        <button
          type="button"
          class="boton-flecha"
          aria-label="Día siguiente"
          :disabled="dia >= hoy"
          @click="moverDia(1)"
        >→</button>
        <span class="text-sm font-bold text-gray-900">{{ etiquetaDia(dia, hoy) }}</span>
      </div>

      <div class="flex flex-wrap gap-2" role="group" aria-label="Filtrar actividad por tipo">
        <button
          v-for="opcion in filtros"
          :key="opcion.valor"
          type="button"
          class="chip"
          :class="tipo === opcion.valor ? 'chip--activo' : ''"
          :aria-pressed="tipo === opcion.valor ? 'true' : 'false'"
          @click="cambiarTipo(opcion.valor)"
        >{{ opcion.etiqueta }}</button>
      </div>

      <div>
        <label for="cliente-actividad" class="mb-1 block text-sm font-semibold text-gray-800">Cliente</label>
        <input
          id="cliente-actividad"
          v-model="clienteTexto"
          type="search"
          inputmode="search"
          placeholder="Nombre, número de cliente o usuario"
          class="min-h-11 w-full rounded-lg border border-gray-300 px-3 text-sm text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        >
        <ul v-if="sugerencias.length" class="mt-1 divide-y divide-gray-200 rounded-lg border border-gray-200" aria-label="Clientes encontrados">
          <li v-for="opcion in sugerencias" :key="opcion.id">
            <button type="button" class="sugerencia" @click="elegirCliente(opcion)">
              {{ opcion.nombre }} <span class="text-gray-600">· N° {{ opcion.numero_cliente }} · {{ opcion.username }}</span>
            </button>
          </li>
        </ul>
        <p v-if="cliente" class="mt-2 flex flex-wrap items-center gap-2 text-sm text-gray-700">
          Filtrando por <strong>{{ clienteEtiqueta }}</strong>
          <button type="button" class="min-h-11 rounded-lg border border-gray-300 px-3 font-semibold hover:bg-gray-50" @click="quitarCliente">Quitar filtro</button>
        </p>
      </div>
    </div>

    <p v-if="resumenError" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800" role="alert">{{ resumenError }}</p>
    <div class="grid gap-3 sm:grid-cols-3" aria-label="Cantidades del día">
      <div class="tarjeta"><p class="tarjeta__numero">{{ textoResumen(resumen.clientes) }}</p><p class="tarjeta__texto">Clientes que ingresaron</p></div>
      <div class="tarjeta"><p class="tarjeta__numero">{{ textoResumen(resumen.ingresos) }}</p><p class="tarjeta__texto">Ingresos</p></div>
      <div class="tarjeta"><p class="tarjeta__numero">{{ textoResumen(resumen.descargas) }}</p><p class="tarjeta__texto">Descargas</p></div>
    </div>

    <section aria-labelledby="lista-actividad" :aria-busy="cargando">
      <h2 id="lista-actividad" class="text-xl font-bold text-gray-900">Movimientos</h2>
      <ActividadLista
        class="mt-2"
        :grupos="grupos"
        :cargando="cargando"
        :error="error"
        :hay-mas="Boolean(siguiente)"
        :mostrar-cliente="true"
        @ver-mas="cargarActividad(false)"
      />
    </section>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import api from '@/services/api'
import {
  agruparActividadPorDia,
  armarParametrosActividadGeneral,
  armarParametrosResumenActividad,
  diaEnArgentina,
  etiquetaDia,
  sumarDias,
  textoResumen,
} from '@/utils/staff'
import ActividadLista from '@/components/staff/ActividadLista.vue'

const filtros = [
  { valor: '', etiqueta: 'Todo' },
  { valor: 'ingreso', etiqueta: 'Ingresos' },
  { valor: 'visto', etiqueta: 'Qué vieron' },
  { valor: 'descarga', etiqueta: 'Descargas' },
]

const hoy = diaEnArgentina(new Date())
const dia = ref(hoy)
const tipo = ref('')
const cliente = ref(null)
const clienteEtiqueta = ref('')
const clienteTexto = ref('')
const sugerencias = ref([])
const eventos = ref([])
const siguiente = ref(null)
const cargando = ref(false)
const error = ref('')
const resumen = reactive({ clientes: null, ingresos: null, descargas: null })
const resumenError = ref('')

let tokenActividad = 0
let tokenResumen = 0
let tokenSugerencias = 0
let debounceCliente = null

const grupos = computed(() => agruparActividadPorDia(eventos.value))

const moverDia = (cantidad) => {
  const nuevo = sumarDias(dia.value, cantidad)
  if (!nuevo || nuevo > hoy) return
  dia.value = nuevo
}

const cargarResumen = async () => {
  const token = ++tokenResumen
  // Sin dato todavía: "—", nunca los números del día anterior.
  resumen.clientes = null
  resumen.ingresos = null
  resumen.descargas = null
  resumenError.value = ''
  try {
    const { data } = await api.get('/api/staff/actividad/resumen/', {
      params: armarParametrosResumenActividad({ dia: dia.value }),
    })
    if (token !== tokenResumen) return
    resumen.clientes = data.clientes ?? 0
    resumen.ingresos = data.ingresos ?? 0
    resumen.descargas = data.descargas ?? 0
  } catch {
    if (token !== tokenResumen) return
    resumenError.value = 'No se pudo cargar el resumen'
  }
}

const cargarActividad = async (reiniciar = true) => {
  if (!reiniciar && !siguiente.value) return
  const token = ++tokenActividad
  if (reiniciar) {
    eventos.value = []
    siguiente.value = null
  }
  cargando.value = true
  error.value = ''
  try {
    const { data } = await api.get('/api/staff/actividad/', {
      params: armarParametrosActividadGeneral({
        tipo: tipo.value || undefined,
        desde: dia.value,
        hasta: dia.value,
        cliente: cliente.value || undefined,
        antesDe: reiniciar ? undefined : siguiente.value,
        limite: 30,
      }),
    })
    if (token !== tokenActividad) return // una respuesta vieja no pisa a la nueva
    eventos.value = reiniciar ? (data.results || []) : [...eventos.value, ...(data.results || [])]
    siguiente.value = data.siguiente || null
  } catch (e) {
    if (token !== tokenActividad) return
    error.value = e?.response?.data?.error || 'No se pudo cargar la actividad.'
  } finally {
    if (token === tokenActividad) cargando.value = false
  }
}

const buscarClientes = async (texto) => {
  const buscar = texto.trim()
  const token = ++tokenSugerencias
  if (buscar.length < 2) {
    sugerencias.value = []
    return
  }
  try {
    const { data } = await api.get('/api/staff/clientes/', {
      params: { buscar, page_size: 5 },
    })
    if (token !== tokenSugerencias) return
    sugerencias.value = data.results || []
  } catch {
    if (token === tokenSugerencias) sugerencias.value = []
  }
}

const elegirCliente = (opcion) => {
  cliente.value = opcion.id
  clienteEtiqueta.value = `${opcion.nombre} (N° ${opcion.numero_cliente})`
  clienteTexto.value = ''
  sugerencias.value = []
}

const quitarCliente = () => {
  cliente.value = null
  clienteEtiqueta.value = ''
  clienteTexto.value = ''
  sugerencias.value = []
}

const cambiarTipo = (valor) => {
  if (tipo.value === valor) return
  tipo.value = valor
}

watch(dia, () => {
  cargarResumen()
  cargarActividad(true)
})

watch([tipo, cliente], () => cargarActividad(true))

watch(clienteTexto, (texto) => {
  tokenSugerencias += 1 // invalida la búsqueda anterior en vuelo
  clearTimeout(debounceCliente)
  debounceCliente = setTimeout(() => buscarClientes(texto), 300)
})

onMounted(() => {
  cargarResumen()
  cargarActividad(true)
})

onBeforeUnmount(() => {
  clearTimeout(debounceCliente)
})
</script>

<style scoped>
.boton-flecha {
  min-height: 44px;
  min-width: 44px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font-weight: 800;
}
.boton-flecha:disabled { opacity: 0.5; cursor: not-allowed; }
.boton-flecha:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }
.chip {
  min-height: 44px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  padding: 0 16px;
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 14px;
  font-weight: 600;
}
.chip--activo { border-color: var(--color-brand-border); background: var(--color-brand-tint); color: var(--color-accent); }
.chip--activo:hover { background: var(--color-primary-100); }
.chip:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }
.sugerencia { display: block; width: 100%; min-height: 44px; padding: 8px 12px; text-align: left; font-size: 14px; color: var(--color-text); }
.sugerencia:hover { background: var(--color-surface-muted); }
.sugerencia:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: -2px; }
.tarjeta { border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); padding: 12px 16px; }
.tarjeta__numero { font-size: 26px; font-weight: 800; color: var(--color-text); font-variant-numeric: tabular-nums; }
.tarjeta__texto { font-size: 13px; color: var(--color-text-muted); }
</style>
