<template>
  <nav v-if="totalItems" class="flex flex-wrap items-center justify-between gap-2 py-3" :aria-label="etiqueta">
    <p class="text-sm text-gray-600">
      Página {{ page }} de {{ Math.max(totalPages, 1) }} · {{ totalItems }} en total
    </p>
    <div class="flex gap-2">
      <button
        type="button"
        class="min-h-11 rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        :disabled="page <= 1"
        @click="$emit('cambiar', page - 1)"
      >Anterior</button>
      <button
        type="button"
        class="min-h-11 rounded-lg border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        :disabled="page >= totalPages"
        @click="$emit('cambiar', page + 1)"
      >Siguiente</button>
    </div>
  </nav>
</template>

<script setup>
defineProps({
  page: { type: Number, default: 1 },
  totalPages: { type: Number, default: 1 },
  totalItems: { type: Number, default: 0 },
  etiqueta: { type: String, default: 'Paginación' },
})

defineEmits(['cambiar'])
</script>
