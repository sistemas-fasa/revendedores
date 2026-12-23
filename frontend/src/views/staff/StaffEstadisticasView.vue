<template>
  <section class="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-6">
    <header>
      <h1 class="text-2xl font-bold text-gray-900 sm:text-3xl">Estadísticas</h1>
      <p class="mt-1 text-sm text-gray-600">Pedidos del portal, sin cancelados.</p>
    </header>

    <div class="flex flex-wrap gap-2" role="group" aria-label="Elegir período">
      <button
        v-for="opcion in PERIODOS_ESTADISTICAS"
        :key="opcion"
        type="button"
        class="chip"
        :class="dias === opcion ? 'chip--activo' : ''"
        :aria-pressed="dias === opcion ? 'true' : 'false'"
        @click="dias = opcion"
      >{{ etiquetaPeriodo(opcion) }}</button>
    </div>

    <p v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800" role="alert">{{ error }}</p>
    <p v-if="cargando && !datos" class="text-sm text-gray-600" aria-live="polite">Cargando estadísticas…</p>

    <template v-if="datos">
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div class="tarjeta">
          <p class="tarjeta__numero">$ {{ formatearMoneda(resumen.ventas) }}</p>
          <p class="tarjeta__texto">Ventas del período</p>
          <p class="tarjeta__detalle">{{ textoVariacion(datos.totales?.ventas, datos.totales?.anterior_ventas) }}</p>
        </div>
        <div class="tarjeta">
          <p class="tarjeta__numero">{{ formatearEntero(resumen.pedidos) }}</p>
          <p class="tarjeta__texto">Pedidos</p>
          <p class="tarjeta__detalle">{{ textoVariacion(datos.totales?.pedidos, datos.totales?.anterior_pedidos) }}</p>
        </div>
        <div class="tarjeta">
          <p class="tarjeta__numero">{{ formatearEntero(datos.clientes_activos) }}</p>
          <p class="tarjeta__texto">Clientes activos</p>
          <p class="tarjeta__detalle">Con algún ingreso en el período</p>
        </div>
        <div class="tarjeta">
          <p class="tarjeta__numero">$ {{ formatearMoneda(resumen.promedio) }}</p>
          <p class="tarjeta__texto">Ventas por día, en promedio</p>
        </div>
      </div>

      <section class="seccion" aria-labelledby="ventas-dia">
        <h2 id="ventas-dia" class="seccion__titulo">Ventas por día</h2>
        <p class="seccion__nota">Días de Argentina, incluidos los que no tuvieron ventas. Sin cancelados.</p>
        <div class="barras" role="img" :aria-label="`Ventas por día de los últimos ${datos.dias} días`">
          <div
            v-for="fila in datos.ventas_por_dia"
            :key="fila.dia"
            class="barra"
            :style="{ height: `${altoBarra(fila.ventas, maxVentas, fila.ventas > 0 ? 4 : 1)}%` }"
            :title="`${etiquetaDiaCorto(fila.dia)}: $ ${formatearMoneda(fila.ventas)} (${fila.pedidos} pedidos)`"
          ></div>
        </div>
        <details class="tabla-detalle">
          <summary>Ver tabla de ventas por día</summary>
          <div class="tabla-scroll">
            <table>
              <caption>Ventas y pedidos por día (sin cancelados)</caption>
              <thead><tr><th scope="col">Día</th><th scope="col">Ventas</th><th scope="col">Pedidos</th></tr></thead>
              <tbody>
                <tr v-for="fila in datos.ventas_por_dia" :key="fila.dia">
                  <th scope="row">{{ fila.dia }}</th>
                  <td>$ {{ formatearMoneda(fila.ventas) }}</td>
                  <td>{{ fila.pedidos }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </section>

      <div class="grid gap-5 lg:grid-cols-2">
        <section class="seccion" aria-labelledby="ingresos-hora">
          <h2 id="ingresos-hora" class="seccion__titulo">Ingresos por hora</h2>
          <p class="seccion__nota">Promedio diario en hora de Argentina.</p>
          <svg class="linea" viewBox="0 0 600 160" role="img" aria-label="Promedio de ingresos por hora">
            <polyline :points="puntosHoras" fill="none" stroke="currentColor" stroke-width="3" />
          </svg>
          <div class="eje-horas" aria-hidden="true"><span>00</span><span>06</span><span>12</span><span>18</span><span>23</span></div>
          <details class="tabla-detalle">
            <summary>Ver tabla de ingresos por hora</summary>
            <div class="tabla-scroll">
              <table>
                <caption>Ingresos por hora, promedio diario</caption>
                <thead><tr><th scope="col">Hora</th><th scope="col">Promedio</th></tr></thead>
                <tbody>
                  <tr v-for="fila in horas" :key="fila.hora">
                    <th scope="row">{{ etiquetaHora(fila.hora) }}</th>
                    <td>{{ fila.promedio }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </details>
        </section>

        <section class="seccion" aria-labelledby="ingresos-dispositivo">
          <h2 id="ingresos-dispositivo" class="seccion__titulo">Ingresos por dispositivo</h2>
          <p class="seccion__nota">Según el navegador con el que entraron.</p>
          <ul class="lista-barras">
            <li v-for="fila in dispositivos" :key="fila.clave">
              <span class="lista-barras__texto">{{ fila.etiqueta }}</span>
              <span class="lista-barras__pista"><span class="lista-barras__relleno" :style="{ width: `${altoBarra(fila.total, maxDispositivo)}%` }"></span></span>
              <span class="lista-barras__valor">{{ fila.total }}</span>
            </li>
          </ul>
          <details class="tabla-detalle">
            <summary>Ver tabla de dispositivos</summary>
            <table>
              <caption>Ingresos por dispositivo</caption>
              <thead><tr><th scope="col">Dispositivo</th><th scope="col">Ingresos</th></tr></thead>
              <tbody>
                <tr v-for="fila in dispositivos" :key="fila.clave">
                  <th scope="row">{{ fila.etiqueta }}</th>
                  <td>{{ fila.total }}</td>
                </tr>
              </tbody>
            </table>
          </details>
        </section>
      </div>

      <div class="grid gap-5 lg:grid-cols-2">
        <section class="seccion" aria-labelledby="rankings-productos">
          <h2 id="rankings-productos" class="seccion__titulo">Productos</h2>
          <div v-for="ranking in rankings" :key="ranking.titulo" class="ranking">
            <h3 class="ranking__titulo">{{ ranking.titulo }}</h3>
            <p v-if="!ranking.items.length" class="text-sm text-gray-600">Sin datos en el período.</p>
            <table v-else class="tabla-simple">
              <caption class="sr-only">{{ ranking.titulo }}</caption>
              <thead><tr><th scope="col">Producto</th><th scope="col">Total</th></tr></thead>
              <tbody>
                <tr v-for="item in ranking.items" :key="item.clave">
                  <th scope="row">{{ item.nombre }}</th>
                  <td>{{ item.total }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="seccion" aria-labelledby="palabras">
          <h2 id="palabras" class="seccion__titulo">Palabras más buscadas</h2>
          <p class="seccion__nota">Sin distinguir mayúsculas ni espacios de más.</p>
          <p v-if="!datos.palabras_buscadas.length" class="text-sm text-gray-600">Sin búsquedas en el período.</p>
          <table v-else class="tabla-simple">
            <caption class="sr-only">Palabras más buscadas</caption>
            <thead><tr><th scope="col">Palabra</th><th scope="col">Búsquedas</th></tr></thead>
            <tbody>
              <tr v-for="item in datos.palabras_buscadas" :key="item.texto">
                <th scope="row">{{ item.texto }}</th>
                <td>{{ item.total }}</td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import api from '@/services/api'
import { formatearMoneda } from '@/utils/staff'
import {
  PERIODOS_ESTADISTICAS,
  altoBarra,
  armarParametrosEstadisticas,
  conPorcentaje,
  etiquetaDiaCorto,
  etiquetaHora,
  etiquetaPeriodo,
  filasDispositivo,
  formatearEntero,
  horasCompletas,
  maximo,
  puntosLinea,
  resumenVentas,
  textoVariacion,
} from '@/utils/staffEstadisticas'

const dias = ref(30)
const datos = ref(null)
const cargando = ref(false)
const error = ref('')

let token = 0

const cargar = async () => {
  const actual = ++token
  cargando.value = true
  error.value = ''
  try {
    const { data } = await api.get('/api/staff/estadisticas/', {
      params: armarParametrosEstadisticas(dias.value),
    })
    if (actual !== token) return // una respuesta vieja no pisa a la nueva
    datos.value = data
  } catch (e) {
    if (actual !== token) return
    error.value = e?.response?.data?.error || 'No se pudieron cargar las estadísticas.'
  } finally {
    if (actual === token) cargando.value = false
  }
}

const resumen = computed(() => resumenVentas(datos.value || {}))
const maxVentas = computed(() => maximo((datos.value?.ventas_por_dia || []).map((fila) => fila.ventas)))
const horas = computed(() => horasCompletas(datos.value?.ingresos_por_hora || []))
const puntosHoras = computed(() => puntosLinea(horas.value.map((fila) => fila.promedio)))
const dispositivos = computed(() => filasDispositivo(datos.value?.ingresos_por_dispositivo || {}))
const maxDispositivo = computed(() => maximo(dispositivos.value.map((fila) => fila.total)))
const rankings = computed(() => {
  if (!datos.value) return []
  return [
    { titulo: 'Más abiertos', items: conPorcentaje(datos.value.productos_abiertos || []) },
    { titulo: 'Con más favoritos', items: conPorcentaje(datos.value.productos_favoritos || []) },
    { titulo: 'Más consultados', items: conPorcentaje(datos.value.productos_consultados || []) },
  ]
})

watch(dias, cargar)
onMounted(cargar)
</script>

<style scoped>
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
.tarjeta { border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); padding: 12px 16px; }
.tarjeta__numero { font-size: 24px; font-weight: 800; color: var(--color-text); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.tarjeta__texto { font-size: 13px; font-weight: 600; color: var(--color-text-muted); }
.tarjeta__detalle { margin-top: 2px; font-size: 12px; color: var(--color-text-muted); }
.seccion { border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); padding: 14px 16px; min-width: 0; }
.seccion__titulo { font-size: 18px; font-weight: 800; color: var(--color-text); }
.seccion__nota { margin-top: 2px; font-size: 12px; color: var(--color-text-muted); }
.barras { display: flex; align-items: flex-end; gap: 2px; height: 140px; margin-top: 12px; border-bottom: 1px solid var(--color-border); }
.barra { flex: 1 1 0; min-width: 2px; background: var(--color-primary-600); border-radius: 2px 2px 0 0; }
.linea { width: 100%; height: 160px; margin-top: 8px; color: var(--color-primary-600); }
.eje-horas { display: flex; justify-content: space-between; font-size: 11px; color: var(--color-text-muted); }
.tabla-detalle { margin-top: 10px; font-size: 13px; color: var(--color-text); }
.tabla-detalle summary { min-height: 44px; display: inline-flex; align-items: center; cursor: pointer; font-weight: 700; color: var(--color-accent); }
.tabla-detalle summary:hover { text-decoration: underline; }
.tabla-scroll { max-height: 260px; overflow: auto; }
.tabla-detalle table, .tabla-simple { width: 100%; border-collapse: collapse; }
.tabla-detalle th, .tabla-detalle td, .tabla-simple th, .tabla-simple td { padding: 4px 6px; text-align: left; border-bottom: 1px solid var(--color-border); }
.tabla-detalle thead th, .tabla-simple thead th { font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--color-text-muted); }
.tabla-simple td { text-align: right; font-variant-numeric: tabular-nums; }
.lista-barras { display: grid; gap: 8px; margin-top: 12px; }
.lista-barras li { display: grid; grid-template-columns: 110px minmax(0, 1fr) 44px; align-items: center; gap: 8px; }
.lista-barras__texto { font-size: 13px; font-weight: 600; color: var(--color-text); }
.lista-barras__pista { height: 12px; border-radius: 999px; background: var(--color-surface-muted); overflow: hidden; }
.lista-barras__relleno { display: block; height: 100%; border-radius: 999px; background: var(--color-primary-600); }
.lista-barras__valor { font-size: 13px; font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; color: var(--color-text); }
.ranking { margin-top: 12px; }
.ranking__titulo { font-size: 14px; font-weight: 800; color: var(--color-text); margin-bottom: 4px; }
</style>
