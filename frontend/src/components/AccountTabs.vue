<template>
  <nav class="flex w-full gap-1 rounded-lg border border-gray-200 bg-white p-1 sm:w-auto" aria-label="Mi cuenta">
    <RouterLink
      v-for="tab in tabs"
      :key="tab.to"
      :to="tab.to"
      class="inline-flex min-h-11 flex-1 items-center justify-center rounded-md px-4 text-sm font-bold transition-colors sm:flex-none"
      :class="route.path === tab.to ? 'bg-red-50 text-red-800' : 'text-gray-600 hover:bg-gray-50 hover:text-gray-950'"
      :aria-current="route.path === tab.to ? 'page' : undefined"
    >
      {{ tab.label }}
    </RouterLink>
  </nav>
</template>

<script setup>
import { useRoute } from 'vue-router'

const tabs = [
  { to: '/comprobantes', label: 'Comprobantes' },
  { to: '/profile', label: 'Mis datos' },
]

const route = useRoute()
</script>
