<template>
  <section class="notas" aria-labelledby="notas-pedido">
    <h4 id="notas-pedido" class="notas__titulo">Notas internas</h4>
    <p class="notas__aviso">Solo las ve el equipo. No se pueden editar ni borrar.</p>

    <p v-if="cargando" class="notas__vacio" aria-live="polite">Cargando notas…</p>
    <p v-else-if="errorLista" class="notas__error" role="alert">{{ errorLista }}</p>
    <p v-else-if="!notas.length" class="notas__vacio">Sin notas todavía.</p>
    <ul v-else class="notas__lista">
      <li v-for="nota in notas" :key="nota.id" class="nota">
        <p class="nota__texto">{{ nota.texto }}</p>
        <p class="nota__meta">{{ nota.autor_nombre || 'Staff' }} · {{ formatDateTime(nota.creada) }}</p>
      </li>
    </ul>

    <form class="notas__form" @submit.prevent="agregar">
      <label :for="`nota-texto-${pedido.id}`" class="notas__label">Nueva nota</label>
      <textarea
        :id="`nota-texto-${pedido.id}`"
        v-model="texto"
        class="notas__campo"
        rows="3"
        placeholder="Escribí una nota para el equipo"
        :disabled="enviando"
        :aria-describedby="`nota-contador${pedido.id}`"
      ></textarea>
      <div class="notas__acciones">
        <p
          :id="`nota-contador${pedido.id}`"
          class="notas__contador"
          :class="{ 'notas__contador--error': excede }"
          aria-live="polite"
        >{{ texto.length }} / {{ LARGO_MAXIMO_NOTA }}</p>
        <button type="submit" class="notas__boton" :disabled="enviando">
          {{ enviando ? 'Agregando…' : 'Agregar nota' }}
        </button>
      </div>
    </form>
    <p v-if="errorEnvio" class="notas__error" role="alert">{{ errorEnvio }}</p>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '@/services/api'
import { LARGO_MAXIMO_NOTA, formatDateTime, validarNota } from '@/utils/staff'

const props = defineProps({
  pedido: { type: Object, required: true },
})

const emit = defineEmits(['nota-agregada'])

const notas = ref([])
const cargando = ref(false)
const errorLista = ref('')
const texto = ref('')
const enviando = ref(false)
const errorEnvio = ref('')

let tokenLista = 0

const excede = computed(() => texto.value.length > LARGO_MAXIMO_NOTA)
const url = computed(() => `/api/staff/pedidos/${props.pedido.id}/notas/`)

const cargar = async () => {
  const token = ++tokenLista
  cargando.value = true
  errorLista.value = ''
  try {
    const { data } = await api.get(url.value)
    if (token !== tokenLista) return // una respuesta vieja no pisa a la nueva
    notas.value = data.results || []
  } catch (e) {
    if (token !== tokenLista) return
    errorLista.value = e?.response?.data?.error || 'No se pudieron cargar las notas.'
  } finally {
    if (token === tokenLista) cargando.value = false
  }
}

const agregar = async () => {
  if (enviando.value) return // doble clic: una sola nota
  const resultado = validarNota(texto.value)
  if (!resultado.valida) {
    errorEnvio.value = resultado.error
    return
  }
  enviando.value = true
  errorEnvio.value = ''
  try {
    const { data } = await api.post(url.value, { texto: resultado.texto })
    notas.value = [...notas.value, data]
    texto.value = ''
    emit('nota-agregada', data)
  } catch (e) {
    // El texto queda tal cual para reintentar sin perderlo.
    errorEnvio.value = e?.response?.data?.error || 'No se pudo guardar la nota. El texto sigue escrito.'
  } finally {
    enviando.value = false
  }
}

onMounted(cargar)
</script>

<style scoped>
.notas { margin-top: 16px; }
.notas__titulo { font-size: 15px; font-weight: 800; color: var(--color-text); }
.notas__aviso { margin-top: 2px; font-size: 12px; color: var(--color-text-muted); }
.notas__lista { display: grid; gap: 8px; margin-top: 8px; }
.nota { padding: 8px 10px; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); }
.nota__texto { font-size: 14px; color: var(--color-text); white-space: pre-wrap; overflow-wrap: anywhere; }
.nota__meta { margin-top: 4px; font-size: 12px; color: var(--color-text-muted); }
.notas__vacio { margin-top: 8px; font-size: 14px; color: var(--color-text-muted); }
.notas__form { margin-top: 12px; }
.notas__label { display: block; font-size: 13px; font-weight: 700; color: var(--color-text); }
.notas__campo {
  margin-top: 4px;
  width: 100%;
  min-height: 44px;
  padding: 8px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 14px;
}
.notas__campo:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }
.notas__acciones { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-top: 6px; }
.notas__contador { font-size: 12px; font-variant-numeric: tabular-nums; color: var(--color-text-muted); }
.notas__contador--error { color: var(--color-danger-strong); font-weight: 700; }
.notas__boton {
  min-height: 44px;
  padding: 0 16px;
  border: 0;
  border-radius: var(--radius-md);
  background: var(--color-primary-700);
  color: var(--color-text-on-primary);
  font-size: 14px;
  font-weight: 700;
}
.notas__boton:disabled { opacity: 0.6; cursor: not-allowed; }
.notas__boton:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }
.notas__error { margin-top: 6px; font-size: 13px; font-weight: 600; color: var(--color-danger-strong); }
</style>
