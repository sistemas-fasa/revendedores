<template>
  <!-- Variante lateral: tira slim en mobile, tarjeta vertical en desktop -->
  <template v-if="variant === 'side'">
    <div
      v-if="visible"
      class="flex items-center gap-2 overflow-hidden rounded-xl border-2 border-[#b50029] bg-[#fffaf0] px-3 py-2 shadow-sm xl:hidden"
    >
      <span class="text-xl leading-none" aria-hidden="true">🎁</span>
      <RouterLink to="/comprobantes" class="min-w-0 flex-1 truncate text-sm font-bold text-[#82001e]">
        ★ Sorteo aniversario: $1.000.000 · sortea 06/01/2027 →
      </RouterLink>
      <button
        v-if="closable"
        type="button"
        aria-label="Ocultar promoción del sorteo"
        class="shrink-0 rounded-full px-2 py-1 text-sm leading-none text-[#82001e]/70 hover:bg-[#b50029]/10"
        @click="dismiss"
      >
        ✕
      </button>
    </div>

    <section
      v-if="visible"
      aria-label="Sorteo mes aniversario"
      class="hidden overflow-hidden rounded-2xl border-2 border-[#b50029] bg-[#fff] shadow-sm xl:block"
    >
      <div class="relative bg-[#b50029] px-3 py-2.5 text-center text-white">
        <p class="text-[10px] font-bold tracking-[2px] text-[#ffda65]">
          ★ ESTAMOS DE FESTEJO ★
        </p>
        <h2 class="mt-0.5 text-base font-bold leading-6">
          SORTEO MES ANIVERSARIO
        </h2>
        <button
          v-if="closable"
          type="button"
          aria-label="Ocultar promoción del sorteo"
          class="absolute right-1.5 top-1.5 rounded-full px-2 py-1 text-sm leading-none text-white/80 hover:bg-white/10 hover:text-white"
          @click="dismiss"
        >
          ✕
        </button>
      </div>

      <div class="bg-[#fffaf0] px-3 py-4 text-center">
        <p class="text-3xl leading-none" aria-hidden="true">🎁</p>
        <p class="mt-1 text-base font-bold leading-6 text-[#030712]">
          ¡Esta factura participa!
        </p>
        <p class="mt-0.5 text-xs leading-5 text-[#4a5565]">
          Sorteamos una orden de compra por
        </p>
        <p class="mt-1 text-3xl font-black leading-9 tracking-tight text-[#b50029]">
          $1.000.000
        </p>

        <div class="mx-auto mt-2 rounded-lg bg-[#ffda65] px-2 py-1.5">
          <p class="text-[10px] font-bold tracking-[2px] text-[#5a3210]">
            FECHA DEL SORTEO
          </p>
          <p class="text-xl font-bold leading-7 text-[#82001e]">
            06/01/2027
          </p>
        </div>

        <p class="mt-2 text-xs leading-5 text-[#4a5565]">
          Participan las facturas emitidas entre el
          <strong>01/12/2026</strong> y el <strong>24/12/2026</strong>.
        </p>

        <RouterLink
          to="/comprobantes"
          class="mt-3 block rounded-lg bg-[#a40026] px-4 py-2 text-sm font-bold text-white shadow hover:bg-[#82001e]"
        >
          Ver mis facturas →
        </RouterLink>
      </div>
    </section>
  </template>

  <section
    v-else-if="visible"
    aria-label="Sorteo mes aniversario"
    class="overflow-hidden rounded-2xl border-2 border-[#b50029] bg-[#fff] shadow-sm"
  >
    <!-- Encabezado -->
    <div class="relative bg-[#b50029] px-4 py-3 text-center text-white sm:px-6">
      <p class="text-[11px] font-bold tracking-[3px] text-[#ffda65]">
        ★ ESTAMOS DE FESTEJO ★
      </p>
      <h2
        :class="[
          'mt-1 font-bold',
          variant === 'compact' ? 'text-lg leading-6' : 'text-xl leading-7 sm:text-2xl sm:leading-8'
        ]"
      >
        SORTEO MES ANIVERSARIO
      </h2>
      <button
        v-if="closable"
        type="button"
        aria-label="Ocultar promoción del sorteo"
        class="absolute right-2 top-2 rounded-full px-2 py-1 text-sm leading-none text-white/80 hover:bg-white/10 hover:text-white"
        @click="dismiss"
      >
        ✕
      </button>
    </div>

    <!-- Cuerpo -->
    <div
      :class="[
        'bg-[#fffaf0] text-center',
        variant === 'compact' ? 'px-4 py-3' : 'px-4 py-5 sm:px-6'
      ]"
    >
      <p
        v-if="variant !== 'compact'"
        class="text-4xl leading-none"
        aria-hidden="true"
      >
        🎁
      </p>
      <p class="mt-1 text-lg font-bold leading-7 text-[#030712]">
        ¡Esta factura participa!
      </p>
      <p class="mt-1 text-sm leading-6 text-[#4a5565]">
        Sorteamos una orden de compra por
      </p>
      <p
        :class="[
          'font-black tracking-tight text-[#b50029]',
          variant === 'compact' ? 'mt-1 text-3xl leading-9' : 'mt-1 text-4xl leading-10 sm:text-5xl'
        ]"
      >
        $1.000.000
      </p>

      <div class="mx-auto mt-3 max-w-md rounded-lg bg-[#ffda65] px-3 py-2">
        <p class="text-[11px] font-bold tracking-[2px] text-[#5a3210]">
          FECHA DEL SORTEO
        </p>
        <p class="text-2xl font-bold leading-8 text-[#82001e]">
          06/01/2027
        </p>
      </div>

      <p class="mt-3 text-sm leading-6 text-[#4a5565]">
        Participan todas las facturas emitidas<br class="hidden sm:block" />
        entre el <strong>01/12/2026</strong> y el <strong>24/12/2026</strong>.
      </p>

      <div
        v-if="variant !== 'compact'"
        class="mt-4 flex flex-col justify-center gap-2 sm:flex-row"
      >
        <RouterLink
          to="/comprobantes"
          class="inline-flex items-center justify-center rounded-lg bg-[#a40026] px-5 py-2.5 text-sm font-bold text-white shadow hover:bg-[#82001e]"
        >
          Ver mis facturas
        </RouterLink>
        <RouterLink
          to="/productos"
          class="inline-flex items-center justify-center rounded-lg border border-[#a40026] bg-[#fff] px-5 py-2.5 text-sm font-bold text-[#a40026] hover:bg-[#fef2f2]"
        >
          Comprar y participar
        </RouterLink>
      </div>
      <RouterLink
        v-else
        to="/comprobantes"
        class="mt-2 inline-block text-sm font-bold text-[#930022] underline hover:text-[#82001e]"
      >
        Ver mis facturas que participan →
      </RouterLink>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  variant: {
    type: String,
    default: 'full',
    validator: (v) => ['full', 'compact', 'side'].includes(v),
  },
  closable: {
    type: Boolean,
    default: false,
  },
  storageKey: {
    type: String,
    default: 'promo_sorteo_aniversario_2026_v2',
  },
})

const INICIO = new Date(2026, 11, 1) // 01/12/2026
const FIN = new Date(2027, 0, 6, 23, 59, 59) // 06/01/2027 inclusive

const dismissed = ref(false)
try {
  dismissed.value = localStorage.getItem(props.storageKey) === '1'
} catch (e) {
  dismissed.value = false
}

const inSeason = computed(() => {
  const now = new Date()
  return now >= INICIO && now <= FIN
})

const visible = computed(() => inSeason.value && !dismissed.value)

const dismiss = () => {
  dismissed.value = true
  try {
    localStorage.setItem(props.storageKey, '1')
  } catch (e) {}
}
</script>
