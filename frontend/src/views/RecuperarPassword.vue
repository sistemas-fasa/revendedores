<template>
  <AuthShell title-id="reset-title">
    <div class="form-heading">
      <span class="form-eyebrow">PORTAL DE CLIENTES</span>
      <h2 id="reset-title">Crear nueva contraseña.</h2>
      <p>Elegí una clave nueva para tu cuenta.</p>
    </div>
    <form @submit.prevent="handleConfirm">
      <div class="field">
        <label for="new-password">Nueva contraseña</label>
        <input id="new-password" v-model="password1" type="password" autocomplete="new-password" required minlength="8" placeholder="Mínimo 8 caracteres" />
      </div>
      <div class="field">
        <label for="new-password2">Repetí la contraseña</label>
        <input id="new-password2" v-model="password2" type="password" autocomplete="new-password" required placeholder="Repetí la contraseña" />
      </div>
      <div v-if="msg" class="success-message" role="status">
        {{ msg }}
        <router-link to="/login" class="inline-link">Ir a ingresar</router-link>
      </div>
      <div v-if="error" class="error-message" role="alert">
        {{ error }}
        <router-link v-if="linkExpired" to="/login" class="inline-link">Volver al login para pedir un link nuevo</router-link>
      </div>
      <button type="submit" class="submit-button" :disabled="loading">
        <span>{{ loading ? 'Guardando...' : 'Guardar nueva contraseña' }}</span>
        <svg v-if="!loading" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M5 12h14m-6-6l6 6-6 6" /></svg>
        <span v-else class="spinner" aria-hidden="true"></span>
      </button>
    </form>
  </AuthShell>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import api from '../services/api'
import AuthShell from '../components/AuthShell.vue'

const route = useRoute()
const password1 = ref('')
const password2 = ref('')
const error = ref('')
const msg = ref('')
const loading = ref(false)
const linkExpired = ref(false)

const handleConfirm = async () => {
  error.value = ''
  msg.value = ''
  linkExpired.value = false
  if (password1.value !== password2.value) {
    error.value = 'Las contraseñas no coinciden.'
    return
  }
  loading.value = true
  try {
    const { data } = await api.post('/api/password-reset/confirm/', {
      uid: route.params.uid,
      token: route.params.token,
      new_password: password1.value,
    })
    msg.value = data.message
  } catch (err) {
    error.value = err.response?.data?.error || 'No se pudo guardar. Intentá más tarde.'
    linkExpired.value = (err.response?.status || 0) === 400
  } finally {
    loading.value = false
  }
}
</script>
