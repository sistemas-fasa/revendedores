<!-- App.vue -->
<template>
  <!-- 1. Layout dinámico -->
  <component :is="layout">
    <router-view />
    <PWAInstaller /> <!-- Agrega el componente de instalación -->
  </component>

</template>

<script setup>
// ✅ 1. Importa el componente correctamente
import { computed, watch } from 'vue';
import { useRoute } from 'vue-router';
import PWAInstaller from './components/PWAInstaller.vue'
import { applyTheme, readTheme } from './utils/theme';

// ✅ 2. Importa layouts
import MainLayout from './layouts/MainLayout.vue';
import AuthLayout from './layouts/AuthLayout.vue';

// ✅ 3. Calcula layout desde el route
const route = useRoute();

const layout = computed(() => {
  return route.meta.layout === 'auth' ? AuthLayout : MainLayout;
});

// ✅ 4. Sincroniza el tema con la ruta: las pantallas de ingreso van siempre
// en claro, sin pisar la preferencia guardada.
const isAuthPath = (path) =>
  path === '/login' || path === '/activar' || path.startsWith('/recuperar/')

let firstRun = true
watch(
  () => route.fullPath,
  () => {
    // En la primera aplicación el router puede no haber resuelto la ruta:
    // el path real (que ya leyó el script en línea) desempata.
    const isAuth =
      route.meta.layout === 'auth' ||
      (firstRun && isAuthPath(window.location.pathname))
    firstRun = false
    applyTheme(isAuth ? 'light' : readTheme());
  },
  { immediate: true }
);

// export default removed because <script setup> provides the component definition
</script>

<style>
/* Estilo base */
body {
  margin: 0;
  font-family: 'Inter', 'Segoe UI', sans-serif;
}
</style>
