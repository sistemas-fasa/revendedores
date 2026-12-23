<template>
  <AuthShell title-id="activar-title">
    <div class="form-heading">
      <span class="form-eyebrow">PORTAL DE CLIENTES</span>
      <h2 id="activar-title">Activá tu cuenta.</h2>
      <p>Ingresá el código de cliente y tu CUIT o DNI. Te enviamos un código de verificación.</p>
    </div>

    <ol class="steps" aria-label="Progreso">
      <li :class="{ active: paso === 1, done: paso > 1 }"><span>1</span> Datos</li>
      <li :class="{ active: paso === 2, done: paso > 2 }"><span>2</span> Verificación</li>
      <li :class="{ active: paso === 3 }"><span>3</span> Usuario y contraseña</li>
    </ol>

    <form v-if="paso === 1" @submit.prevent="iniciar">
      <div class="field">
        <label for="act-codigo">Código de cliente</label>
        <input
          id="act-codigo"
          v-model="codigo"
          type="text"
          inputmode="numeric"
          autocomplete="off"
          placeholder="Ej: 40"
        />
      </div>
      <div class="field">
        <label for="act-doc">CUIT o DNI</label>
        <input
          id="act-doc"
          v-model="documento"
          type="text"
          inputmode="numeric"
          autocomplete="off"
          placeholder="Ej: 20-12345678-6 o 12345678"
        />
        <p class="activation-help">Lo usamos para comprobar que la cuenta es tuya.</p>
      </div>
      <div class="activation-actions">
        <button type="submit" class="submit-button" :disabled="loading">
          <span>{{ loading ? 'Buscando...' : 'Continuar' }}</span>
        </button>
      </div>
    </form>

    <div v-else-if="paso === 2">
      <p class="activation-help">
        Hola, <strong>{{ nombre }}</strong>.
        <template v-if="!enviado">Confirmá a dónde te enviamos el código.</template>
        <template v-else>
          Te enviamos el código por email<span v-if="emailMask"> ({{ emailMask }})</span> y
          WhatsApp<span v-if="whatsappMask"> ({{ whatsappMask }})</span>.
        </template>
      </p>

      <form v-if="!enviado" @submit.prevent="enviar">
        <div class="field">
          <label for="act-email">Email</label>
          <input id="act-email" v-model="email" type="email" autocomplete="email" placeholder="tu@email.com" />
        </div>
        <div class="field">
          <label for="act-wpp">WhatsApp (móvil argentino)</label>
          <input id="act-wpp" v-model="whatsapp" type="tel" autocomplete="tel" placeholder="11-1234-5678" />
        </div>
        <div class="activation-actions">
          <button type="submit" class="submit-button" :disabled="loading">
            <span>{{ loading ? 'Enviando...' : 'Enviarme el código' }}</span>
          </button>
          <button type="button" class="link-button" style="min-height: 44px" :disabled="loading" @click="volverADatos">
            Volver para corregir los datos
          </button>
        </div>
      </form>

      <form v-else @submit.prevent="verificar">
        <div class="field">
          <label for="act-otp">Código de verificación</label>
          <input id="act-otp" v-model="otp" type="text" inputmode="numeric" maxlength="6" placeholder="6 dígitos" />
        </div>
        <p v-if="canales.whatsapp === 'omitido'" class="activation-help">
          WhatsApp no disponible: revisá tu email.
        </p>
        <div class="activation-actions">
          <button type="submit" class="submit-button" :disabled="loading">
            <span>{{ loading ? 'Verificando...' : 'Verificar código' }}</span>
          </button>
          <button type="button" class="link-button" style="min-height: 44px" :disabled="loading" @click="reenviar">
            Reenviar código
          </button>
          <button type="button" class="link-button" style="min-height: 44px" :disabled="loading" @click="volverADatos">
            Volver para corregir los datos
          </button>
        </div>
      </form>
    </div>

    <form v-else @submit.prevent="confirmar">
      <p class="activation-help">
        Código correcto. Elegí tu usuario y creá tu contraseña para entrar al portal.
      </p>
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
      <div class="activation-actions">
        <button type="submit" class="submit-button" :disabled="loading">
          <span>{{ loading ? 'Creando...' : 'Crear contraseña e ingresar' }}</span>
        </button>
      </div>
    </form>

    <div v-if="error" class="error-message" role="alert">
      {{ error }}
      <router-link v-if="yaActiva" to="/login" class="inline-link">Ingresar a mi cuenta</router-link>
    </div>
    <div v-if="msg" class="success-message" role="status">{{ msg }}</div>
    <router-link
      to="/login"
      class="link-button back-link"
      style="min-height: 44px; display: inline-flex; align-items: center"
    >
      Volver al ingreso
    </router-link>
  </AuthShell>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import api from '../services/api'
import AuthShell from '../components/AuthShell.vue'
import { decidir429, esYaActiva, mensajeEnvio, mensajeError } from '../utils/activacion'

const route = useRoute()
const authStore = useAuthStore()

const paso = ref(1)
const codigo = ref('')
const documento = ref('')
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
const yaActiva = ref(false)
const msg = ref('')
const loading = ref(false)

const limpiarAvisos = () => {
  error.value = ''
  yaActiva.value = false
  msg.value = ''
}

const apiError = (err, fallback) => {
  const status = err.response?.status
  const data = err.response?.data
  yaActiva.value = esYaActiva(status, data)
  error.value = mensajeError(status, data, fallback)
}

const volverADatos = () => {
  limpiarAvisos()
  enviado.value = false
  otp.value = ''
  paso.value = 1
}

onMounted(() => {
  if (route.query.codigo) {
    codigo.value = String(route.query.codigo)
  }
})

const iniciar = async () => {
  limpiarAvisos()
  if (!codigo.value.trim() || !documento.value.trim()) {
    error.value = 'Ingresá tu código de cliente y tu CUIT o DNI.'
    return
  }
  loading.value = true
  try {
    const { data } = await api.post('/api/activacion/iniciar/', {
      codigo_cliente: codigo.value.trim(),
      documento: documento.value.trim(),
    })
    nombre.value = data.nombre
    enviado.value = false
    paso.value = 2
  } catch (err) {
    apiError(err, 'No pudimos validar tus datos. Intentá más tarde.')
  } finally {
    loading.value = false
  }
}

const enviar = async () => {
  limpiarAvisos()
  if (!email.value.trim() || !whatsapp.value.trim()) {
    error.value = 'Completá tu email y WhatsApp.'
    return
  }
  loading.value = true
  try {
    const { data } = await api.post('/api/activacion/enviar/', {
      codigo_cliente: codigo.value.trim(),
      documento: documento.value.trim(),
      email: email.value.trim(),
      whatsapp: whatsapp.value.trim(),
    })
    enviado.value = true
    canales.value = data.canales || {}
    emailMask.value = data.email_enmascarado || ''
    whatsappMask.value = data.whatsapp_enmascarado || ''
    msg.value = mensajeEnvio(data)
  } catch (err) {
    const status = err.response?.status
    const data = err.response?.data
    if (status === 429) {
      const decision = decidir429(status, data)
      if (decision.irACodigo) {
        enviado.value = true
        msg.value = decision.mensaje
      } else {
        error.value = decision.mensaje || 'Demasiados intentos. Probá más tarde o comunicate con Ventas.'
      }
    } else {
      apiError(err, 'No pudimos enviar el código. Intentá más tarde.')
    }
  } finally {
    loading.value = false
  }
}

const reenviar = async () => {
  limpiarAvisos()
  loading.value = true
  try {
    const { data } = await api.post('/api/activacion/reenviar/', {
      codigo_cliente: codigo.value.trim(),
    })
    canales.value = data.canales || {}
    emailMask.value = data.email_enmascarado || emailMask.value
    whatsappMask.value = data.whatsapp_enmascarado || whatsappMask.value
    msg.value = 'Te enviamos un código nuevo.'
  } catch (err) {
    apiError(err, 'No pudimos reenviar el código. Intentá más tarde.')
  } finally {
    loading.value = false
  }
}

const verificar = async () => {
  limpiarAvisos()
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
  limpiarAvisos()
  if (loading.value) return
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
