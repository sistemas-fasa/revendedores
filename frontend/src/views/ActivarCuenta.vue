<template>
  <AuthShell title-id="activar-title">
    <div class="form-heading">
      <span class="form-eyebrow">PORTAL DE CLIENTES</span>
      <h2 id="activar-title">Activá tu cuenta.</h2>
      <p>Ingresá el código de cliente de tu factura y te enviamos un código de verificación.</p>
    </div>

    <ol class="steps" aria-label="Progreso">
      <li :class="{ active: paso === 1, done: paso > 1 }"><span>1</span> Código</li>
      <li :class="{ active: paso === 2, done: paso > 2 }"><span>2</span> Verificación</li>
      <li :class="{ active: paso === 3 }"><span>3</span> Usuario y contraseña</li>
    </ol>

    <div v-if="paso === 1">
      <div class="field">
        <label for="act-codigo">Código de cliente</label>
        <input id="act-codigo" v-model="codigo" type="text" inputmode="numeric" placeholder="Ej: 40" />
      </div>
    </div>

    <div v-if="paso === 2">
      <p class="activation-help">Hola, <strong>{{ nombre }}</strong>. Te enviamos el mismo código por email<span v-if="emailMask"> ({{ emailMask }})</span> y WhatsApp<span v-if="whatsappMask"> ({{ whatsappMask }})</span>.</p>
      <div v-if="!enviado">
        <div class="field">
          <label for="act-email">Email</label>
          <input id="act-email" v-model="email" type="email" autocomplete="email" placeholder="tu@email.com" />
        </div>
        <div class="field">
          <label for="act-wpp">WhatsApp (móvil argentino)</label>
          <input id="act-wpp" v-model="whatsapp" type="tel" autocomplete="tel" placeholder="11-1234-5678" />
        </div>
      </div>
      <div v-else>
        <div class="field">
          <label for="act-otp">Código de verificación</label>
          <input id="act-otp" v-model="otp" type="text" inputmode="numeric" maxlength="6" placeholder="6 dígitos" />
        </div>
        <p v-if="canales.whatsapp === 'omitido'" class="activation-help">WhatsApp no disponible: revisá tu email.</p>
      </div>
    </div>

    <div v-if="paso === 3">
      <p class="activation-help">Código correcto. Elegí tu usuario y creá tu contraseña para entrar al portal.</p>
      <div class="field">
        <label for="act-user">Nombre de usuario</label>
        <input id="act-user" v-model="username" type="text" autocomplete="username" :placeholder="codigo" />
      </div>
      <div class="field">
        <label for="act-p1">Nueva contraseña</label>
        <input id="act-p1" v-model="password1" type="password" autocomplete="new-password" placeholder="Mínimo 8 caracteres" />
      </div>
      <div class="field">
        <label for="act-p2">Repetí la contraseña</label>
        <input id="act-p2" v-model="password2" type="password" autocomplete="new-password" placeholder="Igual que arriba" />
      </div>
    </div>

    <div v-if="error" class="error-message" role="alert">{{ error }}</div>
    <div v-if="msg" class="success-message" role="status">{{ msg }}</div>

    <div class="activation-actions">
      <button v-if="paso === 1" type="button" class="submit-button" :disabled="loading" @click="iniciar">
        <span>{{ loading ? 'Buscando...' : 'Continuar' }}</span>
      </button>
      <button v-if="paso === 2 && !enviado" type="button" class="submit-button" :disabled="loading" @click="enviar">
        <span>{{ loading ? 'Enviando...' : 'Enviarme el código' }}</span>
      </button>
      <button v-if="paso === 2 && enviado" type="button" class="submit-button" :disabled="loading" @click="verificar">
        <span>{{ loading ? 'Verificando...' : 'Verificar código' }}</span>
      </button>
      <button v-if="paso === 3" type="button" class="submit-button" :disabled="loading" @click="confirmar">
        <span>{{ loading ? 'Creando...' : 'Crear contraseña e ingresar' }}</span>
      </button>
      <button v-if="paso === 2 && enviado" type="button" class="link-button" :disabled="loading" @click="reenviar">
        Reenviar código
      </button>
      <router-link to="/login" class="link-button back-link">Volver al ingreso</router-link>
    </div>
  </AuthShell>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import api from '../services/api'
import AuthShell from '../components/AuthShell.vue'

const route = useRoute()
const authStore = useAuthStore()

const paso = ref(1)
const codigo = ref('')
const nombre = ref('')
const emailMask = ref('')
const whatsappMask = ref('')
const email = ref('')
const whatsapp = ref('')
const enviado = ref(false)
const canales = ref({})
const otp = ref('')
const username = ref('')
const password1 = ref('')
const password2 = ref('')
const error = ref('')
const msg = ref('')
const loading = ref(false)

const apiError = (err, fallback) => {
  error.value = err.response?.data?.error || fallback
}

onMounted(() => {
  if (route.query.codigo) {
    codigo.value = String(route.query.codigo)
  }
})

const iniciar = async () => {
  error.value = ''
  msg.value = ''
  if (!codigo.value.trim()) {
    error.value = 'Ingresá tu código de cliente.'
    return
  }
  loading.value = true
  try {
    const { data } = await api.post('/api/activacion/iniciar/', { codigo_cliente: codigo.value.trim() })
    nombre.value = data.nombre
    emailMask.value = data.email_enmascarado
    whatsappMask.value = data.whatsapp_enmascarado
    paso.value = 2
  } catch (err) {
    if (err.response?.status === 409 && err.response?.data?.code === 'ya_activa') {
      error.value = 'Esta cuenta ya tiene contraseña. Ingresá con tu usuario o código y tu clave.'
    } else {
      apiError(err, 'No pudimos validar el código. Intentá más tarde.')
    }
  } finally {
    loading.value = false
  }
}

const enviar = async () => {
  error.value = ''
  msg.value = ''
  loading.value = true
  try {
    const { data } = await api.post('/api/activacion/enviar/', {
      codigo_cliente: codigo.value.trim(),
      email: email.value.trim(),
      whatsapp: whatsapp.value.trim(),
    })
    enviado.value = true
    canales.value = data.canales || {}
    msg.value = data.canales?.whatsapp === 'omitido'
      ? 'Te enviamos el código por email. Revisá tu casilla (y spam).'
      : 'Te enviamos el código por email y WhatsApp. Revisá ambos.'
  } catch (err) {
    if (err.response?.status === 429) {
      // Ya hay un código vigente (se envió hace segundos): dejar ingresarlo.
      enviado.value = true
      msg.value = 'Ya te enviamos un código. Ingresalo acá abajo o pedí otro en unos segundos.'
    } else {
      apiError(err, 'No pudimos enviar el código. Intentá más tarde.')
    }
  } finally {
    loading.value = false
  }
}

const reenviar = async () => {
  error.value = ''
  msg.value = ''
  loading.value = true
  try {
    const { data } = await api.post('/api/activacion/reenviar/', {
      codigo_cliente: codigo.value.trim(),
    })
    canales.value = data.canales || {}
    msg.value = 'Te enviamos un código nuevo.'
  } catch (err) {
    apiError(err, 'No pudimos reenviar el código. Intentá más tarde.')
  } finally {
    loading.value = false
  }
}

const verificar = async () => {
  error.value = ''
  msg.value = ''
  if (!otp.value.trim()) {
    error.value = 'Ingresá el código de 6 dígitos.'
    return
  }
  loading.value = true
  try {
    await api.post('/api/activacion/verificar/', {
      codigo_cliente: codigo.value.trim(),
      otp: otp.value.trim(),
    })
    paso.value = 3
  } catch (err) {
    apiError(err, 'No pudimos verificar el código. Intentá más tarde.')
  } finally {
    loading.value = false
  }
}

const confirmar = async () => {
  error.value = ''
  msg.value = ''
  loading.value = true
  try {
    const { data } = await api.post('/api/activacion/confirmar/', {
      codigo_cliente: codigo.value.trim(),
      otp: otp.value.trim(),
      username: username.value.trim(),
      password1: password1.value,
      password2: password2.value,
    })
    await authStore.applySession(data)
  } catch (err) {
    apiError(err, 'No pudimos crear la contraseña. Intentá más tarde.')
    loading.value = false
  }
}
</script>
