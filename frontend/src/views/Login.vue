<template>
  <AuthShell title-id="login-title">
    <div class="form-heading">
      <span class="form-eyebrow">PORTAL DE CLIENTES</span>
      <h2 id="login-title">Qué bueno verte.</h2>
      <p>Ingresá tus datos para acceder a tu cuenta.</p>
    </div>
    <form @submit.prevent="handleSubmit">
      <div class="field">
        <label for="username">Usuario o código de cliente</label>
        <input id="username" v-model="username" name="username" type="text" autocomplete="username" required placeholder="Tu usuario o el código de tu factura" />
      </div>
      <div class="field">
        <label for="password">Contraseña</label>
        <div class="password-field">
          <input id="password" v-model="password" name="password" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" required placeholder="Ingresá tu contraseña" />
          <button type="button" class="password-toggle" :aria-label="showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'" :aria-pressed="showPassword" @click="showPassword = !showPassword">
            <svg v-if="showPassword" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M3 3l18 18M10.6 10.6a2 2 0 002.8 2.8M9.9 5.2A10.8 10.8 0 0112 5c4.5 0 8.2 2.9 9.5 7a11.3 11.3 0 01-3.1 4.6M6.3 6.3A11.3 11.3 0 002.5 12c1.3 4.1 5 7 9.5 7 1.5 0 2.9-.3 4.1-.9" /></svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M2.5 12C3.8 7.9 7.5 5 12 5s8.2 2.9 9.5 7c-1.3 4.1-5 7-9.5 7s-8.2-2.9-9.5-7z"/><circle cx="12" cy="12" r="3" /></svg>
          </button>
        </div>
      </div>
      <div v-if="error" class="error-message" role="alert">{{ error }}</div>
      <button type="submit" class="submit-button" :disabled="loading">
        <span>{{ loading ? 'Ingresando...' : 'Ingresar a mi cuenta' }}</span>
        <svg v-if="!loading" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M5 12h14m-6-6l6 6-6 6" /></svg>
        <span v-else class="spinner" aria-hidden="true"></span>
      </button>

      <div class="register-banner" role="note" aria-label="Solicitar alta por WhatsApp">
        <div class="register-text">
          <strong>¿Todavía no estás registrado?</strong>
          <span>Escribinos por WhatsApp y te damos de alta.</span>
        </div>
        <a
          class="whatsapp-button"
          href="https://wa.me/5493743400209?text=Hola%2C%20quiero%20solicitar%20el%20alta%20en%20el%20Portal%20de%20Ventas%20de%20Ferreter%C3%ADa%20Avenida."
          target="_blank"
          rel="noopener"
        >
          <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 2a8 8 0 1 1-4.1 14.9l-.3-.2-2.9.8.8-2.8-.2-.3A8 8 0 0 1 12 4zm-3.2 4c-.2 0-.5 0-.7.3-.2.3-.9.9-.9 2.2s.9 2.5 1.1 2.7c.1.2 1.9 3.1 4.8 4.1 2.4.9 2.9.7 3.4.7.5-.1 1.7-.7 1.9-1.4.2-.6.2-1.2.2-1.3-.1-.1-.3-.2-.6-.3l-2-1c-.3-.1-.5-.2-.7.1l-.9 1.1c-.2.2-.3.2-.6.1-.9-.4-1.7-.9-2.4-1.6-.6-.6-1-1.2-1.1-1.4-.1-.2 0-.4.1-.5l.5-.6c.2-.2.2-.4.3-.6.1-.2 0-.4 0-.6L8.6 6.2c-.2-.2-.4-.2-.8-.2z"/></svg>
          <span>Solicitar alta por WhatsApp</span>
        </a>
      </div>

      <div class="recovery-toggle">
        <button type="button" class="link-button" @click="showRecovery = !showRecovery">
          ¿Olvidaste tu contraseña?
        </button>
      </div>

      <div v-if="showRecovery" class="recovery-panel">
        <p>Ingresá tu usuario y te enviamos un link a tu email registrado para crear una nueva.</p>
        <div class="recovery-row">
          <input
            v-model="recoveryId"
            type="text"
            placeholder="Tu usuario o email"
            aria-label="Usuario o email para recuperar contraseña"
          />
          <button
            type="button"
            class="secondary-button"
            @click="handleRecovery"
            :disabled="recoveryLoading"
          >
            {{ recoveryLoading ? 'Enviando...' : 'Enviar link' }}
          </button>
        </div>
        <div v-if="recoveryMsg" class="success-message" role="status">{{ recoveryMsg }}</div>
        <div v-if="recoveryError" class="error-message" role="alert">{{ recoveryError }}</div>
      </div>
    </form>
    <div class="activation-toggle">
      <router-link to="/activar" class="link-button">¿Primera vez? Activá tu cuenta</router-link>
    </div>
  </AuthShell>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import api from '../services/api'
import AuthShell from '../components/AuthShell.vue'

const username = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)
const showPassword = ref(false)
const authStore = useAuthStore()
const router = useRouter()

const showRecovery = ref(false)
const recoveryId = ref('')
const recoveryMsg = ref('')
const recoveryError = ref('')
const recoveryLoading = ref(false)

const handleSubmit = async () => {
  error.value = ''
  loading.value = true
  try {
    await authStore.login(username.value.trim(), password.value)
  } catch (err) {
    if (err.response?.status === 401) {
      error.value = 'Usuario o contraseña incorrectos.'
    } else if (err.response?.status === 409 && err.response?.data?.code === 'activacion_pendiente') {
      router.push({ name: 'activar-cuenta', query: { codigo: username.value.trim() } })
      return
    } else {
      error.value = 'No se pudo conectar con el servidor. Intenta más tarde.'
    }
  } finally {
    loading.value = false
  }
}

const handleRecovery = async () => {
  recoveryMsg.value = ''
  recoveryError.value = ''
  if (!recoveryId.value.trim()) {
    recoveryError.value = 'Ingresá tu usuario o email.'
    return
  }
  recoveryLoading.value = true
  try {
    const { data } = await api.post('/api/password-reset/', {
      identificador: recoveryId.value.trim(),
    })
    recoveryMsg.value = data.message
  } catch (err) {
    recoveryError.value = err.response?.data?.error || 'No se pudo enviar el email. Intentá más tarde.'
  } finally {
    recoveryLoading.value = false
  }
}
</script>
