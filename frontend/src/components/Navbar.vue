<template>
  <header class="relative sticky top-0 z-20 border-b border-gray-200 bg-white">
    <div class="px-3 sm:px-4 lg:px-6">
      <!-- Fila superior: marca, navegación de escritorio y acciones -->
      <div class="flex h-16 items-center gap-2 sm:gap-3">
        <RouterLink v-slot="{ href, navigate }" to="/productos" custom>
          <a
            :href="href"
            class="portal-brand-logo min-w-0 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
            aria-label="Ferretería Avenida, Portal de clientes"
            @click="navigate"
          >
            <span class="min-w-0">
              <span class="block truncate text-sm font-bold leading-tight text-gray-950">Ferretería Avenida</span>
              <span class="block truncate text-xs leading-tight text-gray-500">Portal de clientes</span>
            </span>
            <!-- Decoración navideña: sólo presentación, con aria-hidden y fuera del flujo. -->
            <ChristmasDecor part="logo" />
          </a>
        </RouterLink>

        <!-- Navegación principal (escritorio) -->
        <nav aria-label="Principal" class="hidden min-w-0 flex-1 items-center justify-center gap-0.5 md:flex lg:gap-1">
          <RouterLink
            v-for="item in menuPrincipal"
            :key="item.to"
            :to="item.to"
            class="relative flex h-10 shrink-0 items-center justify-center px-1.5 text-xs font-bold transition-colors lg:px-2.5 lg:text-sm"
            :class="seccion === item.seccion ? 'text-gray-950' : 'text-gray-500 hover:text-gray-900'"
            :aria-current="seccion === item.seccion ? 'page' : undefined"
          >
            <span class="whitespace-nowrap">{{ item.label }}</span>
            <span
              aria-hidden="true"
              class="absolute inset-x-2 bottom-0 h-0.5 rounded-full transition-colors"
              :class="seccion === item.seccion ? 'bg-red-600' : 'bg-transparent'"
            ></span>
          </RouterLink>

          <button
            v-if="isStaff"
            ref="adminTriggerDesktop"
            type="button"
            class="relative flex h-10 shrink-0 items-center justify-center gap-1 px-1.5 text-xs font-bold transition-colors lg:px-2.5 lg:text-sm"
            :class="seccion === 'administracion' ? 'text-gray-950' : 'text-gray-500 hover:text-gray-900'"
            :aria-expanded="adminOpen ? 'true' : 'false'"
            aria-controls="admin-menu-panel"
            :aria-current="seccion === 'administracion' && !adminOpen ? 'page' : undefined"
            @click="toggleAdmin"
          >
            <span class="whitespace-nowrap">Administración</span>
            <svg
              xmlns="http://www.w3.org/2000/svg"
              class="h-3 w-3 shrink-0 transition-transform"
              :class="{ 'rotate-180': adminOpen }"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              aria-hidden="true"
            >
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
            <span
              aria-hidden="true"
              class="absolute inset-x-2 bottom-0 h-0.5 rounded-full transition-colors"
              :class="seccion === 'administracion' ? 'bg-red-600' : 'bg-transparent'"
            ></span>
          </button>
        </nav>

        <!-- Acciones -->
        <div class="ml-auto flex shrink-0 items-center gap-1 sm:gap-2 md:ml-0 lg:gap-3">
          <button
            v-if="isInstallable && !isInstalled"
            @click="installApp"
            class="relative flex h-11 w-11 items-center justify-center rounded-lg text-gray-600 transition-colors hover:bg-gray-100 hover:text-red-700 md:hidden"
            title="Instalar aplicación"
            aria-label="Instalar aplicación"
          >
            <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            <span class="absolute right-1 top-1 h-3 w-3 rounded-full bg-red-700"></span>
          </button>

          <button
            type="button"
            @click="toggleThemeButton"
            class="flex h-11 w-11 items-center justify-center rounded-lg text-gray-600 transition hover:bg-gray-100 hover:text-gray-950 md:h-10 md:w-10"
            :aria-label="theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'"
            :title="theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'"
          >
            <svg v-if="theme === 'dark'" xmlns="http://www.w3.org/2000/svg" class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
            </svg>
            <svg v-else xmlns="http://www.w3.org/2000/svg" class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
            </svg>
          </button>

          <RouterLink
            to="/carrito"
            class="relative flex h-11 w-11 items-center justify-center rounded-lg border border-gray-200 bg-white text-gray-600 shadow-sm transition hover:border-red-200 hover:text-red-700 md:h-10 md:w-10"
            aria-label="Ver carrito"
          >
            <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 3h2l.4 2M7 13h10l4-8H5.4M7 13L5.4 5M7 13l-2.293 2.293c-.63.63-.184 1.707.707 1.707H17m0 0a2 2 0 100 4 2 2 0 000-4zm-8 2a2 2 0 11-4 0 2 2 0 014 0z" />
            </svg>
            <span v-if="cart.totalItems > 0" class="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-700 px-1 text-xs font-bold text-white">{{ cart.totalItems }}</span>
          </RouterLink>

          <div v-if="authStore.user" class="hidden items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 px-2 py-1.5 text-sm text-gray-600 sm:flex">
            <div class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-red-700 text-sm font-bold text-white" :title="authStore.user?.username">
              {{ initials }}
            </div>
            <span class="hidden max-w-32 truncate font-semibold text-gray-700 xl:inline" :title="authStore.user?.username">{{ authStore.user?.username }}</span>
          </div>

          <button
            @click="authStore.logout"
            class="ui-button ui-button-secondary h-11 min-w-11 justify-center px-2.5 text-sm md:h-10 md:px-3"
            aria-label="Salir"
          >
            <svg class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
            </svg>
            <span class="hidden lg:inline">Salir</span>
          </button>
        </div>
      </div>

      <!-- Navegación principal (celular): segunda fila, columnas iguales -->
      <!-- En celular queda por encima de la guirnalda (z-10) para que la línea
           de la opción activa no quede tapada; la altura total no cambia. -->
      <nav
        aria-label="Principal"
        class="relative z-10 grid h-11 border-t border-gray-100 md:hidden"
        :class="isStaff ? 'grid-cols-4' : 'grid-cols-3'"
      >
        <RouterLink
          v-for="item in menuPrincipal"
          :key="item.to"
          :to="item.to"
          class="relative flex h-11 min-w-0 items-center justify-center px-1 text-xs font-bold transition-colors"
          :class="seccion === item.seccion ? 'text-gray-950' : 'text-gray-500 hover:text-gray-900'"
          :aria-current="seccion === item.seccion ? 'page' : undefined"
        >
          <span class="truncate">{{ item.label }}</span>
          <span
            aria-hidden="true"
            class="absolute inset-x-1.5 bottom-0 h-0.5 rounded-full transition-colors"
            :class="seccion === item.seccion ? 'bg-red-600' : 'bg-transparent'"
          ></span>
        </RouterLink>

        <button
          v-if="isStaff"
          type="button"
          class="relative flex h-11 min-w-0 items-center justify-center px-1 text-xs font-bold transition-colors"
          :class="seccion === 'administracion' ? 'text-gray-950' : 'text-gray-500 hover:text-gray-900'"
          :aria-expanded="adminOpen ? 'true' : 'false'"
          aria-controls="admin-menu-panel"
          :aria-current="seccion === 'administracion' && !adminOpen ? 'page' : undefined"
          @click="toggleAdmin"
        >
          <span class="truncate">Admin</span>
          <span
            aria-hidden="true"
            class="absolute inset-x-1.5 bottom-0 h-0.5 rounded-full transition-colors"
            :class="seccion === 'administracion' ? 'bg-red-600' : 'bg-transparent'"
          ></span>
        </button>
      </nav>
    </div>

    <!-- Panel de administración: encima del contenido y del buscador fijo,
         debajo de los modales (el navbar es z-20; los modales, z-50). -->
    <div
      v-if="isStaff"
      v-show="adminOpen"
      id="admin-menu-panel"
      ref="adminPanel"
      class="absolute inset-x-0 top-full z-30 max-h-[70vh] overflow-y-auto border-t border-gray-200 bg-white p-2 shadow-xl md:left-auto md:right-4 md:w-80 md:rounded-lg md:border"
    >
      <p class="px-3 py-2 text-xs font-bold uppercase tracking-wide text-gray-500">Administración</p>
      <RouterLink
        v-for="item in menuAdministracion"
        :key="item.to"
        :to="item.to"
        class="flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-semibold transition-colors"
        :class="route.path === item.to ? 'bg-red-50 text-red-800' : 'text-gray-700 hover:bg-red-50 hover:text-red-700'"
        :aria-current="route.path === item.to ? 'page' : undefined"
        @click="closeAdmin(false)"
      >
        <i :class="['fa', item.icon, 'w-5 text-center text-xs']" aria-hidden="true"></i>
        <span class="min-w-0 flex-1 truncate">{{ item.label }}</span>
      </RouterLink>
    </div>

    <!-- Guirnalda navideña: absoluta al pie del navbar, no altera su layout. -->
    <ChristmasDecor part="topbar" />
  </header>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Swal from 'sweetalert2'
import { useAuthStore } from '@/stores/auth'
import { cart } from '@/services/cart'
import ChristmasDecor from '@/components/ChristmasDecor.vue'
import { applyTheme, currentTheme, saveTheme, toggleTheme } from '@/utils/theme'
import { menuAdministracion, menuPrincipal, seccionActiva } from '@/utils/menu'

const route = useRoute()
const authStore = useAuthStore()

const theme = ref(currentTheme())

const toggleThemeButton = () => {
  theme.value = toggleTheme(theme.value)
  saveTheme(theme.value)
  applyTheme(theme.value)
}

const isStaff = computed(() => Boolean(authStore.isStaff))
const seccion = computed(() => seccionActiva(route.path))

// --- Panel de administración ---
const adminOpen = ref(false)
const adminPanel = ref(null)
const adminTriggerDesktop = ref(null)
let adminTrigger = null

// En escritorio el panel se abre debajo del botón "Administración", alineado a
// él y sin salirse de la pantalla; en celular ocupa todo el ancho.
const positionAdminPanel = () => {
  const panel = adminPanel.value
  if (!panel) return
  if (window.innerWidth < 768) {
    panel.style.left = ''
    panel.style.right = ''
    panel.style.width = ''
    return
  }
  const trigger = adminTriggerDesktop.value || adminTrigger
  if (!trigger) return
  const { left } = trigger.getBoundingClientRect()
  const width = Math.min(320, window.innerWidth - 16)
  panel.style.left = `${Math.min(Math.max(8, left), window.innerWidth - width - 8)}px`
  panel.style.right = 'auto'
  panel.style.width = `${width}px`
}

const toggleAdmin = (event) => {
  adminTrigger = event?.currentTarget || adminTrigger
  const abrirConTeclado = event?.detail === 0
  adminOpen.value = !adminOpen.value
  if (!adminOpen.value) return
  nextTick(() => {
    positionAdminPanel()
    // Al abrir con teclado, el siguiente Tab debe entrar al panel.
    if (abrirConTeclado) adminPanel.value?.querySelector('a[href]')?.focus()
  })
}

const closeAdmin = (returnFocus = false) => {
  if (!adminOpen.value) return
  adminOpen.value = false
  if (returnFocus) nextTick(() => adminTrigger?.focus())
}

const onAdminKeydown = (event) => {
  if (event.key === 'Escape' && adminOpen.value) {
    closeAdmin(true)
  }
}

const onAdminClickOutside = (event) => {
  if (!adminOpen.value) return
  const target = event.target
  if (adminPanel.value?.contains(target) || adminTrigger?.contains(target)) return
  closeAdmin(false)
}

// Al pasar de celular a escritorio (o al revés) con el panel abierto, se
// recoloca para el ancho nuevo.
const onResize = () => {
  if (adminOpen.value) positionAdminPanel()
}

// Al cambiar de ruta el panel se cierra.
watch(() => route.fullPath, () => closeAdmin(false))

// --- Instalación de la app ---
const isInstallable = ref(false)
const isInstalled = ref(false)
let deferredPrompt = null

const checkIfInstalled = () => {
  if (window.matchMedia('(display-mode: standalone)').matches) {
    isInstalled.value = true
    isInstallable.value = false
  }
}

const onBeforeInstallPrompt = (e) => {
  e.preventDefault()
  deferredPrompt = e
  isInstallable.value = true
}

const onAppInstalled = () => {
  isInstalled.value = true
  isInstallable.value = false
}

onMounted(() => {
  checkIfInstalled()
  window.addEventListener('beforeinstallprompt', onBeforeInstallPrompt)
  window.addEventListener('appinstalled', onAppInstalled)
  document.addEventListener('keydown', onAdminKeydown)
  document.addEventListener('click', onAdminClickOutside)
  window.addEventListener('resize', onResize)
})

onUnmounted(() => {
  window.removeEventListener('beforeinstallprompt', onBeforeInstallPrompt)
  window.removeEventListener('appinstalled', onAppInstalled)
  document.removeEventListener('keydown', onAdminKeydown)
  document.removeEventListener('click', onAdminClickOutside)
  window.removeEventListener('resize', onResize)
})

const installApp = async () => {
  if (!deferredPrompt) {
    Swal.fire({ icon: 'info', title: 'Instalación', text: 'Tu navegador no soporta la instalación de PWAs', confirmButtonColor: '#c81e1e' })
    return
  }

  try {
    deferredPrompt.prompt()
    await deferredPrompt.userChoice
    deferredPrompt = null
    isInstallable.value = false
  } catch (error) {
    Swal.fire({ icon: 'error', title: 'Error', text: 'Error al instalar la aplicación: ' + (error?.message || ''), confirmButtonColor: '#c81e1e' })
  }
}

const initials = computed(() => {
  const user = authStore.user
  if (!user) return '?'
  return (user.first_name?.[0] || '') + (user.last_name?.[0] || '') || user.username?.[0]?.toUpperCase() || '?'
})
</script>
