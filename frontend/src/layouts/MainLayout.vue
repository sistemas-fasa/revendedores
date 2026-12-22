<template>
  <div class="relative flex h-screen flex-col bg-gray-100 app-canvas">
    <Navbar />

    <main class="min-w-0 flex-1 overflow-y-auto bg-gray-100 app-canvas p-4 sm:p-6">
      <router-view />
    </main>
    <!-- Nieve navideña: capa fija, decorativa y sin interacción (pointer-events: none). -->
    <ChristmasDecor part="snow" />
  </div>
</template>

<script setup>
import Navbar from '@/components/Navbar.vue'
import ChristmasDecor from '@/components/ChristmasDecor.vue'
</script>
