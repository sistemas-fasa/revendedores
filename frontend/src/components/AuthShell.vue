<template>
  <main class="auth-page">
    <section class="brand-panel" aria-label="Ferretería Avenida">
      <div class="brand-top"><img src="/logo.png" alt="Ferretería Avenida S.A." class="brand-logo" /></div>
      <div class="brand-content">
        <span class="eyebrow"><span></span> PORTAL DE CLIENTES</span>
        <h1>Todo lo que buscás,<br /><em>en un solo lugar.</em></h1>
        <p>Encontrá productos y gestioná tus pedidos de forma simple.</p>
      </div>
      <div class="brand-bottom"><span>FERRETERÍA AVENIDA</span><span>Juntos hacemos más.</span></div>
      <div class="brand-mark" aria-hidden="true">A</div>
    </section>

    <section class="form-panel" :aria-labelledby="titleId">
      <div class="form-wrap">
        <div class="auth-form-top">
          <button
            type="button"
            class="auth-theme-toggle"
            :aria-label="theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'"
            :title="theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'"
            @click="toggleThemeButton"
          >
            <svg v-if="theme === 'dark'" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
            </svg>
            <svg v-else xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
            </svg>
          </button>
        </div>

        <slot />

        <p class="form-footer">Ferretería Avenida <span>·</span> Portal de clientes</p>
      </div>
    </section>
  </main>
</template>

<script setup>
import { ref } from 'vue'
import { applyTheme, currentTheme, saveTheme, toggleTheme } from '../utils/theme'

defineProps({
  // Id del título de cada vista, para etiquetar la sección del formulario.
  titleId: { type: String, default: 'auth-title' },
})

const theme = ref(currentTheme())

const toggleThemeButton = () => {
  theme.value = toggleTheme(theme.value)
  saveTheme(theme.value)
  applyTheme(theme.value)
}
</script>
