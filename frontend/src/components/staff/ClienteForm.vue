<template>
  <Teleport to="body">
    <div v-if="abierto" class="cliente-fondo" @click.self="intentarCerrar">
      <div
        ref="dialogo"
        class="cliente-dialogo"
        role="dialog"
        aria-modal="true"
        aria-labelledby="cliente-form-titulo"
        @keydown="alTeclear"
      >
        <header class="cliente-dialogo__cabecera">
          <h2 id="cliente-form-titulo" class="cliente-dialogo__titulo">
            {{ esEdicion ? `Editar cliente ${cliente?.numero_cliente || ''}` : 'Nuevo cliente' }}
          </h2>
          <button type="button" class="cliente-dialogo__cerrar" aria-label="Cerrar" @click="intentarCerrar">×</button>
        </header>

        <form class="cliente-form" novalidate @submit.prevent="guardar">
          <p v-if="errorGeneral" class="cliente-form__general" role="alert">{{ errorGeneral }}</p>
          <p v-if="cargandoAuxiliares" class="text-sm text-gray-600" aria-live="polite">Cargando opciones…</p>

          <h3 class="cliente-form__seccion">Datos de usuario</h3>
          <div class="cliente-form__grilla">
            <div class="campo">
              <label for="cf-username" class="etiqueta">Usuario <span aria-hidden="true">*</span></label>
              <input id="cf-username" v-model.trim="formulario.username" type="text" autocomplete="off" class="control" :aria-invalid="Boolean(errores.username)" :aria-describedby="errores.username ? 'cf-username-error' : undefined">
              <p v-if="errores.username" id="cf-username-error" class="error-campo">{{ errores.username }}</p>
            </div>
            <div class="campo">
              <label for="cf-email" class="etiqueta">Email <span aria-hidden="true">*</span></label>
              <input id="cf-email" v-model.trim="formulario.email" type="email" autocomplete="off" class="control" :aria-invalid="Boolean(errores.email)" :aria-describedby="errores.email ? 'cf-email-error' : undefined">
              <p v-if="errores.email" id="cf-email-error" class="error-campo">{{ errores.email }}</p>
            </div>
            <div class="campo">
              <label for="cf-password" class="etiqueta">
                Contraseña <span v-if="!esEdicion" aria-hidden="true">*</span>
                <span v-else class="font-normal">(opcional)</span>
              </label>
              <input id="cf-password" v-model="formulario.password" type="password" autocomplete="new-password" class="control" :aria-invalid="Boolean(errores.password)" :aria-describedby="errores.password ? 'cf-password-error' : 'cf-password-ayuda'">
              <p id="cf-password-ayuda" class="ayuda">{{ esEdicion ? 'Dejala vacía para no cambiarla. Si la cambiás, usá 8 caracteres como mínimo.' : 'Mínimo 8 caracteres.' }}</p>
              <p v-if="errores.password" id="cf-password-error" class="error-campo">{{ errores.password }}</p>
            </div>
            <div class="campo">
              <label for="cf-activo" class="etiqueta">Estado</label>
              <select id="cf-activo" v-model="formulario.is_active" autocomplete="off" class="control">
                <option :value="true">Activo</option>
                <option :value="false">Inactivo</option>
              </select>
            </div>
            <div class="campo">
              <label for="cf-nombre-persona" class="etiqueta">Nombre <span aria-hidden="true">*</span></label>
              <input id="cf-nombre-persona" v-model.trim="formulario.first_name" type="text" autocomplete="off" class="control">
            </div>
            <div class="campo">
              <label for="cf-apellido" class="etiqueta">Apellido <span aria-hidden="true">*</span></label>
              <input id="cf-apellido" v-model.trim="formulario.last_name" type="text" autocomplete="off" class="control">
            </div>
          </div>

          <h3 class="cliente-form__seccion">Datos comerciales</h3>
          <div class="cliente-form__grilla">
            <div v-if="!esEdicion" class="campo">
              <label for="cf-numero" class="etiqueta">Número de cliente <span aria-hidden="true">*</span></label>
              <input id="cf-numero" v-model.trim="formulario.numero_cliente" type="text" autocomplete="off" class="control" :aria-invalid="Boolean(errores.numero_cliente)" :aria-describedby="errores.numero_cliente ? 'cf-numero-error' : undefined">
              <p v-if="errores.numero_cliente" id="cf-numero-error" class="error-campo">{{ errores.numero_cliente }}</p>
            </div>
            <div class="campo">
              <label for="cf-nombre-comercial" class="etiqueta">Nombre comercial <span aria-hidden="true">*</span></label>
              <input id="cf-nombre-comercial" v-model.trim="formulario.nombre" type="text" autocomplete="off" class="control">
            </div>
            <div class="campo">
              <label for="cf-lista" class="etiqueta">Lista de precio <span aria-hidden="true">*</span></label>
              <select id="cf-lista" v-model="formulario.lista_precio" autocomplete="off" class="control">
                <option v-for="lista in auxiliares.listas_precio" :key="lista.value" :value="lista.value">{{ lista.label }}</option>
              </select>
            </div>

            <div class="campo" @focusout="alSalirLocalidad">
              <label for="cf-localidad" class="etiqueta">Localidad <span aria-hidden="true">*</span></label>
              <input
                id="cf-localidad"
                v-model="busquedaLocalidad"
                type="text"
                role="combobox"
                autocomplete="off"
                aria-controls="cf-localidades"
                aria-autocomplete="list"
                :aria-expanded="mostrarLocalidades ? 'true' : 'false'"
                class="control"
                :aria-invalid="Boolean(errores.codigo_localidad)"
                :aria-describedby="errores.codigo_localidad ? 'cf-localidad-error' : 'cf-localidad-ayuda'"
                @focus="mostrarLocalidades = true"
                @input="mostrarLocalidades = true"
                @keydown.esc.prevent="mostrarLocalidades = false"
              >
              <p id="cf-localidad-ayuda" class="ayuda">{{ localidadElegidaNombre || 'Buscá y elegí una localidad.' }}</p>
              <p v-if="errores.codigo_localidad" id="cf-localidad-error" class="error-campo">{{ errores.codigo_localidad }}</p>
              <ul v-if="mostrarLocalidades" id="cf-localidades" class="opciones" role="listbox" aria-label="Localidades">
                <li v-for="localidad in localidadesFiltradas" :key="localidad.codigo" role="option" :aria-selected="formulario.codigo_localidad === localidad.codigo">
                  <button type="button" class="opciones__boton" @click="elegirLocalidad(localidad)">{{ localidad.nombre }}</button>
                </li>
                <li v-if="!localidadesFiltradas.length" class="opciones__vacio">Sin coincidencias.</li>
              </ul>
            </div>

            <div class="campo">
              <label for="cf-pago" class="etiqueta">Condición de pago <span aria-hidden="true">*</span></label>
              <select id="cf-pago" v-model="formulario.condicion_pago" autocomplete="off" class="control" :aria-invalid="Boolean(errores.condicion_pago)" :aria-describedby="errores.condicion_pago ? 'cf-pago-error' : undefined">
                <option value="">Elegir condición</option>
                <option v-for="forma in auxiliares.formas_pago" :key="forma.id" :value="forma.id">{{ forma.nombre }}</option>
              </select>
              <p v-if="errores.condicion_pago" id="cf-pago-error" class="error-campo">{{ errores.condicion_pago }}</p>
            </div>
            <div class="campo">
              <label for="cf-iva" class="etiqueta">Tipo responsable IVA <span aria-hidden="true">*</span></label>
              <select id="cf-iva" v-model="formulario.tipo_responsable_iva" autocomplete="off" class="control">
                <option v-for="tipo in auxiliares.tipos_responsable_iva" :key="tipo.value" :value="tipo.value">{{ tipo.label }}</option>
              </select>
            </div>
            <div class="campo">
              <label for="cf-regimen" class="etiqueta">Régimen de percepción</label>
              <select id="cf-regimen" v-model="formulario.regimen_percepcion" autocomplete="off" class="control">
                <option v-for="regimen in auxiliares.regimenes_percepcion" :key="regimen.value" :value="regimen.value">{{ regimen.label }}</option>
              </select>
            </div>
            <div class="campo">
              <label for="cf-cuit" class="etiqueta">CUIT</label>
              <input id="cf-cuit" v-model.trim="formulario.cuit" type="text" autocomplete="off" class="control">
            </div>
            <div v-if="esEdicion" class="campo">
              <label for="cf-whatsapp" class="etiqueta">WhatsApp</label>
              <input id="cf-whatsapp" v-model.trim="formulario.whatsapp" type="tel" autocomplete="off" class="control" placeholder="11-1234-5678">
            </div>
            <div class="campo campo--ancho">
              <label for="cf-direccion" class="etiqueta">Dirección</label>
              <textarea id="cf-direccion" v-model.trim="formulario.direccion" rows="2" autocomplete="off" class="control"></textarea>
            </div>
          </div>

          <div v-if="esEdicion" class="cliente-form__permisos">
            <label class="permiso"><input v-model="formulario.puede_descargar_lista" type="checkbox"> Puede descargar la lista de artículos</label>
            <label class="permiso"><input v-model="formulario.is_staff" type="checkbox"> Es staff (acceso a Administración)</label>
          </div>

          <footer class="cliente-form__acciones">
            <button type="button" class="boton boton--secundario" @click="intentarCerrar">Cancelar</button>
            <button type="submit" class="boton boton--principal" :disabled="guardando">
              {{ guardando ? 'Guardando…' : (esEdicion ? 'Guardar cambios' : 'Crear cliente') }}
            </button>
          </footer>
        </form>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import api from '@/services/api'

const props = defineProps({
  abierto: { type: Boolean, default: false },
  cliente: { type: Object, default: null },
})
const emit = defineEmits(['cerrar', 'guardado'])

const vacio = () => ({
  username: '', email: '', password: '', first_name: '', last_name: '',
  numero_cliente: '', nombre: '', lista_precio: '1', codigo_localidad: '',
  condicion_pago: '', tipo_responsable_iva: 'F', regimen_percepcion: '',
  cuit: '', direccion: '', is_active: true, whatsapp: '',
  puede_descargar_lista: false, is_staff: false,
})

const formulario = reactive(vacio())
const errores = reactive({})
const errorGeneral = ref('')
const guardando = ref(false)
const cargandoAuxiliares = ref(false)
const auxiliares = reactive({
  localidades: [], formas_pago: [], listas_precio: [],
  tipos_responsable_iva: [], regimenes_percepcion: [],
})
const busquedaLocalidad = ref('')
const mostrarLocalidades = ref(false)
const dialogo = ref(null)
const inicial = ref('')
let focoAnterior = null

const esEdicion = computed(() => Boolean(props.cliente))
const hayCambios = computed(() => JSON.stringify(formulario) !== inicial.value)

const localidadElegidaNombre = computed(() => {
  const loc = auxiliares.localidades.find((item) => item.codigo === formulario.codigo_localidad)
  return loc?.nombre || ''
})

const localidadesFiltradas = computed(() => {
  const texto = busquedaLocalidad.value.trim().toLowerCase()
  return auxiliares.localidades
    .filter((loc) => !texto || loc.nombre.toLowerCase().includes(texto) || loc.codigo.includes(texto))
    .slice(0, 8)
})

const cargarAuxiliares = async () => {
  if (auxiliares.localidades.length) return
  cargandoAuxiliares.value = true
  try {
    const { data } = await api.get('/api/staff/clientes/datos-auxiliares/')
    Object.assign(auxiliares, data)
  } catch {
    errorGeneral.value = 'No se pudieron cargar las opciones del formulario.'
  } finally {
    cargandoAuxiliares.value = false
  }
}

const reiniciar = () => {
  Object.keys(errores).forEach((clave) => delete errores[clave])
  errorGeneral.value = ''
  Object.assign(formulario, vacio())
  busquedaLocalidad.value = ''
  mostrarLocalidades.value = false
  if (props.cliente) {
    const c = props.cliente
    Object.assign(formulario, {
      username: c.username || '', email: c.email || '', password: '',
      first_name: c.first_name || '', last_name: c.last_name || '',
      numero_cliente: c.numero_cliente || '', nombre: c.nombre || '',
      lista_precio: c.lista_precio || '1',
      codigo_localidad: c.localidad?.codigo || c.codigo_localidad || '',
      condicion_pago: c.condicion_pago?.id || c.condicion_pago || '',
      tipo_responsable_iva: c.tipo_responsable_iva || 'F',
      regimen_percepcion: c.regimen_percepcion || '',
      cuit: c.cuit || '', direccion: c.direccion || '',
      is_active: c.is_active !== false, whatsapp: c.whatsapp || '',
      puede_descargar_lista: Boolean(c.puede_descargar_lista),
      is_staff: Boolean(c.is_staff),
    })
    busquedaLocalidad.value = localidadElegidaNombre.value
  }
  inicial.value = JSON.stringify(formulario)
}

watch(() => props.abierto, async (abierto) => {
  if (abierto) {
    focoAnterior = document.activeElement
    reiniciar()
    await cargarAuxiliares()
    // Las opciones llegan después de reiniciar: mostrar la localidad actual.
    if (props.cliente && formulario.codigo_localidad) {
      busquedaLocalidad.value = localidadElegidaNombre.value
    }
    await nextTick()
    dialogo.value?.querySelector('form input, form select, form textarea, form button')?.focus()
  } else {
    formulario.password = ''
    focoAnterior?.focus?.()
  }
})

const elegirLocalidad = (localidad) => {
  formulario.codigo_localidad = localidad.codigo
  busquedaLocalidad.value = localidad.nombre
  mostrarLocalidades.value = false
}

const alSalirLocalidad = (evento) => {
  if (!evento.currentTarget.contains(evento.relatedTarget)) mostrarLocalidades.value = false
}

const intentarCerrar = () => {
  if (guardando.value) return
  if (hayCambios.value && !window.confirm('Hay cambios sin guardar. ¿Cerrar igual?')) return
  emit('cerrar')
}

const alTeclear = (evento) => {
  if (evento.key === 'Escape') {
    evento.preventDefault()
    intentarCerrar()
    return
  }
  if (evento.key !== 'Tab' || !dialogo.value) return
  const focusables = dialogo.value.querySelectorAll(
    'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
  )
  if (!focusables.length) return
  const primero = focusables[0]
  const ultimo = focusables[focusables.length - 1]
  if (evento.shiftKey && document.activeElement === primero) {
    evento.preventDefault()
    ultimo.focus()
  } else if (!evento.shiftKey && document.activeElement === ultimo) {
    evento.preventDefault()
    primero.focus()
  }
}

const errorDeServidor = (mensaje) => {
  const texto = String(mensaje || 'No se pudo guardar el cliente.')
  if (/localidad/i.test(texto)) errores.codigo_localidad = texto
  else if (/pago/i.test(texto)) errores.condicion_pago = texto
  else if (/usuario|username/i.test(texto)) errores.username = texto
  else if (/email/i.test(texto)) errores.email = texto
  else if (/número de cliente|numero_cliente/i.test(texto)) errores.numero_cliente = texto
  else errorGeneral.value = texto
}

const guardar = async () => {
  Object.keys(errores).forEach((clave) => delete errores[clave])
  errorGeneral.value = ''
  const requeridos = esEdicion.value
    ? [['email', 'El email es obligatorio.'], ['codigo_localidad', 'Elegí una localidad.'], ['condicion_pago', 'Elegí una condición de pago.']]
    : [
        ['username', 'El usuario es obligatorio.'], ['email', 'El email es obligatorio.'],
        ['password', 'La contraseña es obligatoria.'], ['first_name', 'El nombre es obligatorio.'],
        ['last_name', 'El apellido es obligatorio.'], ['numero_cliente', 'El número de cliente es obligatorio.'],
        ['nombre', 'El nombre comercial es obligatorio.'], ['codigo_localidad', 'Elegí una localidad.'],
        ['condicion_pago', 'Elegí una condición de pago.'],
      ]
  for (const [campo, mensaje] of requeridos) {
    if (!String(formulario[campo] ?? '').trim()) errores[campo] = mensaje
  }
  // No guardar en silencio una localidad anterior si el texto no coincide.
  const localidad = auxiliares.localidades.find((item) => item.codigo === formulario.codigo_localidad)
  if (auxiliares.localidades.length && (!localidad || busquedaLocalidad.value.trim() !== localidad.nombre)) {
    errores.codigo_localidad = 'Elegí una localidad de la lista.'
  }
  const password = String(formulario.password || '')
  if (password && password.length < 8) {
    errores.password = 'La contraseña debe tener al menos 8 caracteres.'
  }
  if (Object.keys(errores).length) {
    errorGeneral.value = 'Revisá los campos marcados.'
    return
  }

  const payload = { ...formulario }
  if (esEdicion.value) {
    delete payload.numero_cliente
    if (!payload.password) delete payload.password
  }
  guardando.value = true
  try {
    if (esEdicion.value) {
      await api.put(`/api/staff/clientes/${props.cliente.id}/`, payload)
      emit('guardado', { id: props.cliente.id, creado: false })
    } else {
      const { data } = await api.post('/api/staff/clientes/', payload)
      emit('guardado', { id: data.cliente_id, creado: true })
    }
    formulario.password = ''
  } catch (error) {
    errorDeServidor(error?.response?.data?.error)
  } finally {
    guardando.value = false
  }
}
</script>

<style scoped>
.cliente-fondo { position: fixed; inset: 0; z-index: 50; display: flex; align-items: flex-start; justify-content: center; overflow-y: auto; padding: 16px; background: rgb(0 0 0 / 0.5); }
.cliente-dialogo { width: 100%; max-width: 760px; margin: auto; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); color: var(--color-text); box-shadow: var(--shadow-raised); }
.cliente-dialogo__cabecera { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 16px; border-bottom: 1px solid var(--color-border); }
.cliente-dialogo__titulo { font-size: 18px; font-weight: 800; }
.cliente-dialogo__cerrar { min-width: 44px; min-height: 44px; border-radius: var(--radius-md); font-size: 24px; line-height: 1; color: var(--color-text-muted); }
.cliente-dialogo__cerrar:hover { background: var(--color-surface-muted); color: var(--color-text); }
.cliente-form { display: grid; gap: 14px; padding: 16px; }
.cliente-form__general { border: 1px solid var(--color-danger-border); border-radius: var(--radius-md); background: var(--color-danger-soft); color: var(--color-danger-strong); padding: 8px 10px; font-size: 14px; font-weight: 600; }
.cliente-form__seccion { font-size: 15px; font-weight: 800; color: var(--color-text); }
.cliente-form__grilla { display: grid; gap: 12px; grid-template-columns: 1fr; }
.campo { position: relative; display: grid; gap: 4px; min-width: 0; }
.campo--ancho { grid-column: 1 / -1; }
.etiqueta { font-size: 13px; font-weight: 700; color: var(--color-text-strong); }
.control { width: 100%; min-height: 44px; border: 1px solid var(--color-border-field); border-radius: var(--radius-md); background: var(--color-surface); color: var(--color-text); padding: 8px 10px; font-size: 14px; }
.control:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 1px; }
.ayuda { font-size: 12px; color: var(--color-text-muted); }
.error-campo { font-size: 12px; font-weight: 600; color: var(--color-danger-strong); }
.opciones { position: absolute; z-index: 2; top: 100%; left: 0; right: 0; max-height: 220px; overflow-y: auto; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface-elevated); box-shadow: var(--shadow-raised); }
.opciones__boton { display: block; width: 100%; min-height: 44px; padding: 8px 10px; text-align: left; font-size: 14px; color: var(--color-text); }
.opciones__boton:hover, .opciones__boton:focus-visible { background: var(--color-surface-muted); outline: none; }
.opciones__vacio { padding: 10px; font-size: 13px; color: var(--color-text-muted); }
.cliente-form__permisos { display: grid; gap: 8px; }
.permiso { display: flex; align-items: center; gap: 8px; min-height: 44px; font-size: 14px; font-weight: 600; color: var(--color-text); }
.permiso input { width: 20px; height: 20px; accent-color: var(--color-primary); }
.cliente-form__acciones { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; padding-top: 8px; border-top: 1px solid var(--color-border); }
.boton { min-height: 44px; padding: 0 16px; border-radius: var(--radius-md); font-size: 14px; font-weight: 700; }
.boton--principal { background: var(--color-primary-700); color: var(--color-text-on-primary); }
.boton--principal:hover { background: var(--color-primary-800); }
.boton--principal:disabled { opacity: 0.6; cursor: wait; }
.boton--secundario { border: 1px solid var(--color-border); background: var(--color-surface); color: var(--color-text); }
.boton:focus-visible { outline: 2px solid var(--color-primary-600); outline-offset: 2px; }

@media (min-width: 640px) {
  .cliente-form__grilla { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
