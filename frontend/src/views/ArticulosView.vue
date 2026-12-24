<script setup>
import { ref, onMounted, onUnmounted, watch, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/services/api'
import { usePermisoDescarga } from '@/services/permisoDescarga'

const puedeDescargarLista = usePermisoDescarga()
import * as XLSX from 'xlsx'

import { cart } from '@/services/cart';
import MobileOrderDrawer from '@/components/MobileOrderDrawer.vue';
import QuickLoadPanel from '@/components/QuickLoadPanel.vue';
import OrderSidebar from '@/components/OrderSidebar.vue';
import StockBadge from '@/components/StockBadge.vue';
import ProductRow from '@/components/ProductRow.vue';
import SugerenciasCompra from '@/components/SugerenciasCompra.vue'
import ActionButton from '@/components/ui/ActionButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import PromoAniversario from '@/components/PromoAniversario.vue'
import { formatDate } from '@/utils/fechas.js'
import { etiquetaConConteo } from '@/utils/menu.js'
import { FILTROS_CATALOGO, filtroActivo, parametrosCatalogo } from '@/utils/filtrosCatalogo.js'
import { parametrosListaPersonalizada } from '@/utils/listaPersonalizada.js'
import { cajasPara, esM2, normalizarCantidad, pasoCantidad, restarPaso, sumarPaso } from '@/utils/cantidades'
import { crearRegistrador } from '@/utils/productosAbiertos.js'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()

// Registro silencioso de productos abiertos: no bloquea ni avisa nada.
// Para staff no se envía nada (el panel de staff no registra sus propias vistas).
const registrarProductoAbierto = crearRegistrador({
  enviar: ({ clave, tipo }) => {
    if (authStore.user?.is_staff) return null
    return api.post('/api/productos-abiertos/', { clave, tipo })
  },
})

// Estado del modal de imagen
const showImageModal = ref(false)
const selectedArticulo = ref(null)

// Estado del modal de filtros (móvil)
const showMobileFilters = ref(false)

// Estado del modal de carrito
const modalCarrito = ref({
  visible: false,
  articulo: null,
  tipo: '', // 'C', 'A', 'M' o vacío
  cantidad: 1,
  peso: 0,
  superficie: 0,
  subtotal: 0
})

// --- Filtros ---
const modalidad = ref('retira')
const conImpuestos = ref(true)
const condicionPago = ref('')

// Estado para formas de pago
const formasPago = ref([])
const loadingFormasPago = ref(false)
const formasPagoLoaded = ref(false)
const condicionPagoDefaultId = ref('')

// Estado de artículos
const articulos = ref([])
const loading = ref(false)
const error = ref(null)
const searchQuery = ref('')
const searchInputRef = ref(null)
const cartSidebarCollapsed = ref(localStorage.getItem('order_sidebar_collapsed') === '1')
const showQuickLoad = ref(false)
const showCommercialConditions = ref(false)

const selectedPaymentLabel = computed(() => {
  const selected = formasPago.value.find(fp => fp.id === condicionPago.value)
  if (!selected) return 'Condición de pago'

  let label = selected.nombre
  if (selected.descuento > 0) label += ` (-${selected.descuento}%)`
  if (selected.punitorio > 0) label += ` (punitorio +${selected.punitorio}%)`
  return label
})

// Autocompletado
const showSuggestions = ref(false)
const suggestions = ref([])

// Paginación
const currentPage = ref(1)
const totalPages = ref(1)
const totalItems = ref(0)
const pageSize = ref(12)
const pageSizeOptions = [12, 24, 36, 48, 60, 72, 84, 96]
// Blindaje de carrera entre pedidos de lista (ver fetchArticulos)
let listAbort = null
let listSeq = 0
// Corte de la lista personalizada: el de la página 1 se conserva al paginar.
let listCorte = null

// Detectar si es escritorio
const isDesktop = ref(window.innerWidth >= 768)
const route = useRoute()
// Filtros del catálogo: qué parámetros se envían y cuál queda activo.
// Toda la lógica vive en utils/filtrosCatalogo (pura y con tests).
const filtrosActivos = computed(() => parametrosCatalogo(route.query))
const filtroActivoId = computed(() => filtroActivo(route.query))

const router = useRouter()
// (Se ha eliminado el modal de ofertas: control de sesión y flags ya no son necesarios)

// Control de debounce
let searchTimeout = null

const normalizePageSize = (value) => {
  const parsed = Number(value)

  if (!Number.isFinite(parsed) || parsed <= 0) {
    return 12
  }

  const matchingOption = pageSizeOptions.find(option => option === parsed)
  if (matchingOption) {
    return matchingOption
  }

  return 12
}

const pageStartItem = computed(() => {
  if (totalItems.value === 0) return 0
  return (currentPage.value - 1) * pageSize.value + 1
})

const pageEndItem = computed(() => {
  if (totalItems.value === 0) return 0
  return Math.min(currentPage.value * pageSize.value, totalItems.value)
})

const searchTerm = computed(() => searchQuery.value.trim())

const resultsSummary = computed(() => {
  const total = totalItems.value
  if (!searchTerm.value) {
    return `${total} artículo${total === 1 ? '' : 's'}`
  }

  return `${total} resultado${total === 1 ? '' : 's'} para «${searchTerm.value}»`
})

// Línea de condiciones que afectan el precio: siempre visible y completa en el title.
const entregaImpuestosTexto = computed(() => {
  const entrega = modalidad.value === 'retira' ? 'Retira' : 'Reparto'
  const impuestos = conImpuestos.value ? 'Con impuestos' : 'Sin impuestos'
  return `${entrega} · ${impuestos}`
})

const condicionesTexto = computed(() =>
  `${selectedPaymentLabel.value} · ${entregaImpuestosTexto.value}`
)

const filtrosCatalogo = computed(() => FILTROS_CATALOGO.map((filtro) => ({
  ...filtro,
  label: filtro.id === 'oferta'
    ? etiquetaConConteo('Ofertas', authStore.offersCount)
    : filtro.id === 'discontinuados'
      ? etiquetaConConteo('Discontinuados', authStore.discontinuedCount)
      : filtro.label,
  activo: filtro.id === filtroActivoId.value,
})))

const abrirCondiciones = () => {
  if (isDesktop.value) {
    showCommercialConditions.value = true
  } else {
    showMobileFilters.value = true
  }
}

const paginationItems = computed(() => {
  if (totalPages.value <= 1) {
    return [{ type: 'page', value: 1 }]
  }

  const siblingCount = isDesktop.value ? 1 : 0
  const firstPage = 1
  const lastPage = totalPages.value
  const leftSibling = Math.max(currentPage.value - siblingCount, firstPage)
  const rightSibling = Math.min(currentPage.value + siblingCount, lastPage)
  const items = []

  items.push({ type: 'page', value: firstPage })

  if (leftSibling > firstPage + 1) {
    items.push({ type: 'ellipsis', value: 'left-ellipsis' })
  }

  const middleStart = Math.max(leftSibling, firstPage + 1)
  const middleEnd = Math.min(rightSibling, lastPage - 1)

  for (let page = middleStart; page <= middleEnd; page += 1) {
    items.push({ type: 'page', value: page })
  }

  if (rightSibling < lastPage - 1) {
    items.push({ type: 'ellipsis', value: 'right-ellipsis' })
  }

  if (lastPage > firstPage) {
    items.push({ type: 'page', value: lastPage })
  }

  return items
})

// Función para formatear moneda
const formatCurrency = (value) => {
  const number = parseFloat(value)
  if (isNaN(number)) return value
  return new Intl.NumberFormat('es-ES', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(number)
}

// === SEMÁFORO DE STOCK (usa stock_efectivo del backend, fallback a stock) ===
const getEfectivo = (art) => {
  if (!art) return null
  const raw = art.stock_efectivo ?? art.stock
  const n = parseFloat(raw)
  return Number.isFinite(n) ? n : null
}

const getEstadoStock = (art) => {
  if (!art) return 'sin_datos'
  if (art.stock_estado) return art.stock_estado
  const ef = getEfectivo(art)
  if (ef === null) return 'sin_datos'
  if (ef <= 0) return 'rojo'
  const min = parseFloat(art.stock_minimo)
  if (!Number.isFinite(min)) return 'verde'
  return ef <= min ? 'amarillo' : 'verde'
}

const esTipoSuperficie = (art) => esM2(art)

// Bloquea sin stock; en m² no compara cantidades (unidad distinta al stock)
const validarStock = (articulo, cantidad) => {
  const ef = getEfectivo(articulo)
  if (ef === null) return true
  if (ef <= 0) {
    showNotification(`Sin stock disponible, por favor consulte: ${articulo.nombre}`, 'error')
    return false
  }
  if (!esTipoSuperficie(articulo) && cantidad > ef) {
    showNotification('La cantidad supera el stock disponible, por favor consulte', 'error')
    return false
  }
  return true
}

// Formatear cantidad/stock para mostrar en la UI
const formatStock = (value) => {
  const n = parseFloat(value)
  if (isNaN(n)) return value || '0'
  // Mostrar sin decimales si es entero, sino hasta 2 decimales
  const opts = Number.isInteger(n) ? { maximumFractionDigits: 0 } : { minimumFractionDigits: 0, maximumFractionDigits: 2 }
  return n.toLocaleString('es-AR', opts)
}


const escapeHtml = (value) => String(value ?? '')
  .replace(/&/g, '&amp;')
  .replace(/</g, '&lt;')
  .replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;')
  .replace(/'/g, '&#039;')

const escapeRegExp = (value) => String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

const highlightMatch = (value) => {
  const safeValue = escapeHtml(value)
  const term = searchTerm.value

  if (!term) return safeValue

  const regex = new RegExp(`(${escapeRegExp(escapeHtml(term))})`, 'ig')
  return safeValue.replace(regex, '<mark class="search-highlight">$1</mark>')
}

// Buscar campo de vencimiento de oferta en el objeto artículo
const ofertaExpiryFields = ['oferta_vencimiento','fecha_venc_oferta','venc_oferta','oferta_vto','oferta_fin','oferta_fecha','fecha_fin_oferta','vencimiento_oferta']
const getOfferExpiry = (art) => {
  if (!art) return null
  for (const f of ofertaExpiryFields) {
    if (art[f]) return art[f]
  }
  return null
}

// === Cargar filtros guardados del localStorage ===
const loadSavedFilters = (defaultId = '') => {
  const savedModalidad = localStorage.getItem('articulos_modalidad')
  if (savedModalidad === 'retira' || savedModalidad === 'reparto') {
    modalidad.value = savedModalidad
  }

  const savedImpuestos = localStorage.getItem('articulos_con_impuestos')
  if (savedImpuestos === 'true') {
    conImpuestos.value = true
  } else if (savedImpuestos === 'false') {
    conImpuestos.value = false
  }

  const validIds = formasPago.value.map(fp => String(fp.id))
  const savedCondicion = localStorage.getItem('condicion_pago')

  if (savedCondicion && validIds.includes(String(savedCondicion))) {
    // Prioridad 1: última selección del usuario (si sigue vigente para su lista)
    condicionPago.value = formasPago.value.find(fp => String(fp.id) === String(savedCondicion))?.id ?? savedCondicion
  } else if (defaultId && validIds.includes(String(defaultId))) {
    // Prioridad 2: condición habitual del cliente
    condicionPago.value = formasPago.value.find(fp => String(fp.id) === String(defaultId))?.id ?? defaultId
  } else if (defaultId && formasPago.value.some(fp => fp.id === defaultId)) {
    condicionPago.value = defaultId
  } else if (formasPago.value.length > 0) {
    // Fallback: evitar que quede vacío (distorsiona precios)
    condicionPago.value = formasPago.value[0].id
  } else {
    condicionPago.value = ''
  }
  // Persistir la resolución para que el resto de la app (carrito, revisión)
  // use siempre la misma condición efectiva.
  saveFilters()

  const savedPageSize = localStorage.getItem('articulos_page_size')
  pageSize.value = normalizePageSize(savedPageSize)
}

// === Guardar filtros en localStorage ===
const saveFilters = () => {
  localStorage.setItem('articulos_modalidad', modalidad.value)
  localStorage.setItem('articulos_con_impuestos', String(conImpuestos.value))
  localStorage.setItem('condicion_pago', condicionPago.value)
}

const focusSearchInput = () => {
  if (!searchInputRef.value) return
  searchInputRef.value.focus({ preventScroll: true })
}

const updatePageSize = (value) => {
  const nextPageSize = normalizePageSize(value)

  if (nextPageSize === pageSize.value) {
    return
  }

  pageSize.value = nextPageSize
  localStorage.setItem('articulos_page_size', String(nextPageSize))
  currentPage.value = 1
  fetchArticulos()
}

// === TOAST NOTIFICATIONS (cola) ===
const toasts = ref([])

const showNotification = (message, type = 'info') => {
  const id = Date.now() + Math.random()
  const toast = { id, message, type }

  toasts.value.push(toast)

  // Eliminar automáticamente después de 3 segundos
  setTimeout(() => {
    toasts.value = toasts.value.filter(t => t.id !== id)
  }, 3000)
}

// Cerrar toast manually
const removeToast = (id) => {
  toasts.value = toasts.value.filter(t => t.id !== id)
}

// === FETCH ARTÍCULOS ===
const fetchArticulos = async () => {
  loading.value = true
  error.value = null
  // Blindaje: abortar el pedido anterior y ignorar respuestas viejas.
  // Sin esto, un click rápido de página deja el loading colgado o muestra
  // datos de otra página (el paginador desaparece y "queda en la primera").
  if (listAbort) { try { listAbort.abort() } catch (e) {} }
  listAbort = new AbortController()
  const seq = ++listSeq
  const signal = listAbort.signal
  try {
    // Fetch de favoritos en paralelo
    const favoritesPromise = api.get('/api/favoritos/', { signal }).then(res => res.data.map(fav => fav.articulo));

    const params = {
      page: currentPage.value,
      page_size: pageSize.value,
      modalidad: modalidad.value,
      con_impuestos: conImpuestos.value,
    };

    // Solo enviar condición si hay una seleccionada; si se omite,
    // el backend usa la condición habitual del cliente.
    if (condicionPago.value !== '' && condicionPago.value !== null && condicionPago.value !== undefined) {
      params.condicion_pago = condicionPago.value
    }

    if (searchQuery.value.trim()) {
      params.search = searchQuery.value.trim();
    }

    // Filtros del catálogo (todos, pedidos antes, favoritos, ofertas,
    // discontinuados): el backend los combina entre sí y con la búsqueda.
    Object.assign(params, filtrosActivos.value)

    // Con "Todos" y sin búsqueda, la lista se personaliza por cliente y día.
    // El corte de la página 1 se conserva al paginar.
    const personalizada = parametrosListaPersonalizada({
      pagina: currentPage.value,
      busqueda: searchQuery.value,
      filtros: filtrosActivos.value,
      corteAnterior: listCorte,
    })
    listCorte = personalizada.corte
    Object.assign(params, personalizada.params)

    const responsePromise = api.get('/api/articulos/', { params, signal, timeout: 30000 });

    // Esperar ambas respuestas
    const [articulosResponse, favoriteArticuloIds] = await Promise.all([responsePromise, favoritesPromise]);

    // Si mientras tanto arrancó otro fetch (click rápido), ignorar esta respuesta
    if (seq !== listSeq) return;

    const fetchedArticulos = articulosResponse.data.results;

    // Las filas son nuevas y vienen sin precio: hay que volver a pedirlos,
    // también los ya vistos (si no, quedaban en "Cargando precio…").
    versionLista += 1
    preciosVistosSet.clear()

    // Marcar favoritos y precios disponibles (comportamiento normal)
    articulos.value = fetchedArticulos.map(art => ({
      ...art,
      is_favorito: favoriteArticuloIds.includes(art.clave),
      mostrar_precio: art.mostrar_precio || false,
      consultandoPrecio: false
    }))

    totalItems.value = articulosResponse.data.count;
    totalPages.value = articulosResponse.data.total_pages;
    currentPage.value = articulosResponse.data.current_page;

    updateSuggestions();

    // Precios automáticos: pedir ya los que falten (una sola request en lote,
    // sin registrar interés; el interés se loguea en acciones reales).
    pedirPreciosFaltantes();

    // Ya no mostramos modal de ofertas desde la UI
  } catch (err) {
    if (err?.code === 'ERR_CANCELED' || err?.name === 'CanceledError') return
    const detalle = err?.response?.status || err?.code || (err && err.message) || 'sin detalle'
    error.value = `No se pudieron cargar los artículos (${detalle}). Intente más tarde.`
    showNotification(`No se pudieron cargar los artículos (${detalle}). Intente más tarde.`, 'error');
    console.error('Error al cargar artículos:', err);
  } finally {
    if (seq === listSeq) loading.value = false;
  }
};

// === GESTIONAR FAVORITOS ===
const toggleFavorite = async (articulo) => {
  const originalIsFavorito = articulo.is_favorito;
  articulo.is_favorito = !articulo.is_favorito; // Optimistic update

  try {
    if (articulo.is_favorito) {
      await api.post('/api/favoritos/', { articulo: articulo.clave });
      showNotification('Agregado a favoritos', 'success');
      
      // Si ahora es favorito, actualizar para mostrar el precio
      articulo.mostrar_precio = true;
      // Recargar artículos para obtener precios actualizados
      fetchArticulos();
    } else {
      // El ID para DELETE es la clave del artículo
      const url = `/api/favoritos/${articulo.clave}/`.trim();
      await api.delete(url);
      showNotification('Eliminado de favoritos', 'info');
      
      // Si ya no es favorito, ocultar el precio
      articulo.mostrar_precio = false;
      articulo.precio_lista = null;
    }
  } catch (err) {
    articulo.is_favorito = originalIsFavorito; // Revert on error
    showNotification('No se pudo actualizar el favorito. Intente de nuevo.', 'error');
    console.error('Error al actualizar favorito:', err);
  }
};

// === PRECIOS AUTOMÁTICOS ===
// Al terminar cada listado se piden los precios faltantes en lote (rápido,
// una sola request). NO registra interés: eso se loguea solo en acciones
// reales (agregar al pedido) vía logInteresPrecio, una vez por sesión.
const preciosVistosSet = new Set()
const colaPrecios = new Set()
let versionLista = 0
let flushPreciosTimer = null
let flushPreciosRegistrar = false
const INTERES_LOGUEADO_KEY = 'interes_logueado'
let interesLogueado = new Set()
try { interesLogueado = new Set(JSON.parse(sessionStorage.getItem(INTERES_LOGUEADO_KEY) || '[]')) } catch (e) {}

function necesitaPrecio(art) {
  return art && !art.mostrar_precio && !art.precio_lista && !art.consultandoPrecio && !art.precioError
    && !preciosVistosSet.has(art.clave) && !colaPrecios.has(art.clave)
}

function programarFlushPrecios(registrar = false) {
  flushPreciosRegistrar = flushPreciosRegistrar || registrar
  if (flushPreciosTimer) return
  flushPreciosTimer = setTimeout(() => {
    flushPreciosTimer = null
    const r = flushPreciosRegistrar
    flushPreciosRegistrar = false
    flushPreciosLote(r)
  }, 400)
}

async function flushPreciosLote(registrar = false) {
  // Vaciar PRIMERO: necesitaPrecio excluye lo que está en cola, así que
  // filtrar antes del clear dejaba siempre la lista vacía (bug silencioso).
  const pendientes = [...colaPrecios]
  colaPrecios.clear()
  const claves = pendientes.filter((c) => necesitaPrecio(articulos.value.find((x) => x.clave === c)))
  if (!claves.length) return
  const version = versionLista
  claves.forEach((c) => {
    const a = articulos.value.find((x) => x.clave === c)
    if (a) a.consultandoPrecio = true
  })
  try {
    const payload = { claves, modalidad: modalidad.value, con_impuestos: conImpuestos.value, registrar }
    if (condicionPago.value !== '' && condicionPago.value != null) payload.condicion_pago = condicionPago.value
    const post = api.post('/api/consultar-precios-lote/', payload, { timeout: 45000 })
    const { data } = await Promise.race([
      post,
      new Promise((_, reject) => setTimeout(() => reject(new Error('timeout precios lote')), 20000)),
    ])
    // Precios de un listado anterior (otra búsqueda o condición): no pisar.
    if (version !== versionLista) return
    const precios = data.precios || {}
    claves.forEach((c) => {
      const a = articulos.value.find((x) => x.clave === c)
      if (!a) return
      a.consultandoPrecio = false
      if (precios[c] !== undefined && precios[c] !== null) {
        a.precio_lista = precios[c]
        a.mostrar_precio = true
      } else {
        a.precioError = true
      }
      preciosVistosSet.add(c)
    })
  } catch (err) {
    if (version !== versionLista) return
    console.error('Error al consultar precios en lote:', err)
    claves.forEach((c) => {
      const a = articulos.value.find((x) => x.clave === c)
      if (a) { a.consultandoPrecio = false; a.precioError = true }
    })
  }
}

// Pide ya los precios de todo lo renderizado sin precio (llamar sincrónico
// tras cada listado: no depende de observers ni timers para arrancar).
function pedirPreciosFaltantes() {
  let n = 0
  articulos.value.forEach((a) => {
    if (n < 60 && necesitaPrecio(a)) { colaPrecios.add(a.clave); n++ }
  })
  if (n) programarFlushPrecios(false)
}

function reintentarPrecio(art) {
  art.precioError = false
  preciosVistosSet.delete(art.clave)
  if (necesitaPrecio(art)) { colaPrecios.add(art.clave); programarFlushPrecios(false) }
}

// Interés real (agregar al pedido): loguea UNA vez por sesión vía el endpoint
// individual, sin tocar la UI (el precio ya está visible).
function logInteresPrecio(art) {
  if (!art || interesLogueado.has(art.clave)) return
  interesLogueado.add(art.clave)
  try { sessionStorage.setItem(INTERES_LOGUEADO_KEY, JSON.stringify([...interesLogueado].slice(-1000))) } catch (e) {}
  const payload = { articulo_clave: art.clave, modalidad: modalidad.value, con_impuestos: conImpuestos.value }
  if (condicionPago.value !== '' && condicionPago.value != null) payload.condicion_pago = condicionPago.value
  api.post('/api/consultar-precio/', payload).catch(() => {})
}

// === CONSULTAR PRECIO INDIVIDUAL (fallback / reintento puntual) ===
const consultarPrecio = async (articulo) => {
  try {
    // Mostrar loading en el botón
    const articuloIndex = articulos.value.findIndex(art => art.clave === articulo.clave);
    if (articuloIndex !== -1) {
      articulos.value[articuloIndex].consultandoPrecio = true;
    }

    const consultaData = {
      articulo_clave: articulo.clave,
      modalidad: modalidad.value,
      con_impuestos: conImpuestos.value,
    };
    if (condicionPago.value !== '' && condicionPago.value !== null && condicionPago.value !== undefined) {
      consultaData.condicion_pago = condicionPago.value
    }
    
    console.log('Enviando consulta de precio:', consultaData);
    
    const response = await api.post('/api/consultar-precio/', consultaData);
    
    console.log('Respuesta del servidor:', response.data);
    
    if (response.data.success && response.data.articulo.precio_lista !== null) {
      // Actualizar el artículo con el precio obtenido
      if (articuloIndex !== -1) {
        articulos.value[articuloIndex].precio_lista = response.data.articulo.precio_lista;
        articulos.value[articuloIndex].mostrar_precio = true;
        articulos.value[articuloIndex].consultandoPrecio = false;
      }
      
      showNotification(`Precio: $${formatCurrency(response.data.articulo.precio_lista)}`, 'success');
    } else {
      throw new Error(`Precio no disponible: ${response.data.articulo.precio_lista}`);
    }
  } catch (err) {
    console.error('Error al consultar precio:', err);
    
    // Quitar loading del botón
    const articuloIndex = articulos.value.findIndex(art => art.clave === articulo.clave);
    if (articuloIndex !== -1) {
      articulos.value[articuloIndex].consultandoPrecio = false;
    }
    
    const errorMsg = err.response?.data?.error || err.message || 'No se pudo consultar el precio. Intente de nuevo.';
    showNotification(errorMsg, 'error');
  }
};

// === FETCH FORMAS DE PAGO ===
const fetchFormasPago = async () => {
  loadingFormasPago.value = true
  try {
    const response = await api.get('/api/formas-pago/')
    const payload = response.data
    // Compatibilidad: el backend nuevo devuelve objeto {formas_pago, default_id},
    // el anterior devolvía el array directamente.
    const lista = Array.isArray(payload) ? payload : (payload.formas_pago || [])
    const defaultId = Array.isArray(payload) ? '' : (payload.default_id || '')
    formasPago.value = lista
    condicionPagoDefaultId.value = defaultId ? String(defaultId) : ''
    loadSavedFilters(defaultId)
  } catch (err) {
    console.error('Error al cargar formas de pago:', err)
    condicionPago.value = ''
    showNotification('No se pudieron cargar las condiciones de pago.', 'error')
  } finally {
    loadingFormasPago.value = false
    formasPagoLoaded.value = true
  }
}

// === DEBOUNCE EN BÚSQUEDA ===
let syncingFromRoute = false
watch(searchQuery, () => {
  if (syncingFromRoute) return
  if (searchTimeout) clearTimeout(searchTimeout)

  if (!searchQuery.value.trim()) {
    currentPage.value = 1
    fetchArticulos()
    return
  }

  searchTimeout = setTimeout(() => {
    currentPage.value = 1
    fetchArticulos()
  }, 500)
})

// Al cambiar condición de pago
watch(condicionPago, () => {
  if (!formasPagoLoaded.value) return
  saveFilters()
  currentPage.value = 1
  fetchArticulos()
})

// Al cambiar otros filtros
watch([modalidad, conImpuestos], () => {
  saveFilters()
  currentPage.value = 1
  fetchArticulos()
})

// Un solo watch para los filtros de la URL: al cambiar de filtro vuelve a la
// página 1 y hace una única carga (aunque la navegación cambie varios params).
watch(
  [
    () => route.query.pedidos_antes,
    () => route.query.favoritos,
    () => route.query.oferta,
    () => route.query.discontinuados,
  ],
  () => {
    currentPage.value = 1
    fetchArticulos()
  }
)

// Query `buscar`: link directo a un artículo (ej. desde un mail).
// Sincroniza el input de búsqueda sin pelear con el debounce del usuario.
watch(() => route.query.buscar, (val) => {
  const next = typeof val === 'string' ? val : ''
  if (next === searchQuery.value) return
  if (searchTimeout) clearTimeout(searchTimeout)
  syncingFromRoute = true
  searchQuery.value = next
  syncingFromRoute = false
  currentPage.value = 1
  fetchArticulos()
})

// Registrar vistas de ofertas/discontinuados (una vez por session)
const trackArticuloView = async (tipo) => {
  const key = `view_logged_${tipo}`
  try {
    if (sessionStorage.getItem(key)) return
    await api.post('/api/track-articulos-view/', { tipo })
    sessionStorage.setItem(key, '1')
  } catch (e) {
    // no bloquear UI si falla el tracking
  }
}

watch(() => route.query.discontinuados, (val) => {
  if (val) trackArticuloView('discontinuado')
})

watch(() => route.query.oferta, (val) => {
  if (val) trackArticuloView('oferta')
})

// Actualizar sugerencias
const updateSuggestions = () => {
  const query = searchQuery.value.toLowerCase()
  if (!query) {
    suggestions.value = []
    return
  }

  suggestions.value = articulos.value
    .filter(art =>
      art.clave.toLowerCase().includes(query) ||
      art.nombre.toLowerCase().includes(query)
    )
    .slice(0, 5)
}

// Cambiar página
const changePage = (page) => {
  if (page >= 1 && page <= totalPages.value && page !== currentPage.value) {
    currentPage.value = page
    fetchArticulos()
  }
}

// Limpiar búsqueda
const clearSearch = () => {
  searchQuery.value = ''
  currentPage.value = 1
  // Sacar `buscar` de la URL para que un refresh no la reaplique
  if (route.query.buscar !== undefined) {
    router.replace({ path: route.path, query: { ...route.query, buscar: undefined } })
  }
  fetchArticulos()
}

// Estados vacíos propios de los filtros nuevos (con "Ver todos").
// Con búsqueda activa se mantiene el mensaje genérico de siempre.
const estadoVacio = computed(() => {
  if (searchTerm.value) return null
  if (filtroActivoId.value === 'favoritos') {
    return {
      title: 'Todavía no marcaste favoritos.',
      description: 'Tocá el corazón de un producto para guardarlo.',
    }
  }
  if (filtroActivoId.value === 'pedidos_antes') {
    return {
      title: 'Todavía no hiciste pedidos por el portal.',
      description: 'Acá vas a ver lo que ya pediste.',
    }
  }
  return null
})

const verTodos = () => {
  router.push('/productos')
}

// Seleccionar sugerencia
const selectSuggestion = (articulo) => {
  searchQuery.value = articulo.nombre
  showSuggestions.value = false
  currentPage.value = 1
  fetchArticulos()
}

// Exportar a Excel (Favoritos únicamente)
const exportToExcel = async () => {
  try {
    // Mostrar loading notification
    showNotification('Preparando exportación de favoritos...', 'info')
    
    // Llamar al endpoint optimizado de backend
    const exportParams = {
      modalidad: modalidad.value,
      con_impuestos: conImpuestos.value,
    }
    if (condicionPago.value !== '' && condicionPago.value !== null && condicionPago.value !== undefined) {
      exportParams.condicion_pago = condicionPago.value
    }
    const response = await api.get('/api/exportar-favoritos/', {
      params: exportParams
    })
    
    if (response.data.success) {
      const { data, total_articulos, parametros, message } = response.data
      
      if (data.length === 0) {
        showNotification('No tienes artículos favoritos para exportar.', 'info')
        return
      }
      
      // Crear archivo Excel con los datos optimizados del backend
      const excelData = data.map(art => ({
        'Clave': art.clave,
        'Nombre': art.nombre,
        'Unidad': art.unidad,
        'Peso': art.peso,
        'IVA': `${art.iva}%`,
        'Precio Actual': art.precio_actual,
        'Modalidad': art.modalidad,
        'Con Impuestos': art.con_impuestos ? 'Sí' : 'No',
        'Última Actualización': art.ultima_actualizacion,
      }))

      const worksheet = XLSX.utils.json_to_sheet(excelData)
      const workbook = XLSX.utils.book_new()
      XLSX.utils.book_append_sheet(workbook, worksheet, 'Artículos Favoritos')
      
      // Generar nombre de archivo con parámetros
      const fecha = new Date().toISOString().split('T')[0]
      const fileName = `favoritos_${parametros.modalidad}_${parametros.con_impuestos ? 'con' : 'sin'}_impuestos_${fecha}.xlsx`
      
            const fileData = XLSX.write(workbook, { bookType: 'xlsx', type: 'array' })
      const fileBlob = new Blob([fileData], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
      })
      const fileUrl = URL.createObjectURL(fileBlob)
      const downloadLink = document.createElement('a')
      downloadLink.href = fileUrl
      downloadLink.download = fileName
      document.body.appendChild(downloadLink)
      downloadLink.click()
      downloadLink.remove()
      window.setTimeout(() => URL.revokeObjectURL(fileUrl), 1000)

      
      showNotification(`✅ ${total_articulos} artículos favoritos exportados correctamente.`, 'success')
      
    } else {
      showNotification('Error al preparar la exportación.', 'error')
    }
    
  } catch (error) {
    console.error('Error en exportación:', error)
    if (error.response?.data?.error) {
      showNotification(error.response.data.error, 'error')
    } else {
      showNotification('Error al exportar favoritos. Intenta nuevamente.', 'error')
    }
  }
}

// Función para abrir imagen
const openImageModal = (articulo) => {
  if (!articulo || !articulo.imagen) {
    showNotification('Este artículo no tiene imagen disponible.', 'error')
    return
  }
  selectedArticulo.value = articulo
  showImageModal.value = true
  registrarProductoAbierto(articulo.clave, 'foto')
}

// Cerrar modal de imagen
const closeImageModal = () => {
  showImageModal.value = false
  selectedArticulo.value = null
}

// Cerrar modal de filtros
const closeFilterModal = () => {
  showMobileFilters.value = false
}

// Aplicar filtros (cierra modal y recarga)
const applyFilters = () => {
  saveFilters()
  currentPage.value = 1
  fetchArticulos()
  closeFilterModal()
}

// === FUNCIONES DEL MODAL DE CARRITO ===
const abrirModalCarrito = (articulo) => {
  console.log('📦 Abriendo modal para artículo:', articulo)
  
  // Si es campoa1='c', inicializar con 1 artículo y su peso correspondiente
  const cantidadInicial = 1
  const campoa1Inicial = (articulo.campoa1 || '').toLowerCase()
  const pesoInicial = campoa1Inicial === 'c' ? (parseFloat(articulo.peso) || 0) : 0
  
  modalCarrito.value = {
    visible: true,
    articulo: articulo,
    tipo: articulo.campoa1 || '',
    cantidad: cantidadInicial,
    peso: pesoInicial,
    superficie: 0,
    subtotal: articulo.precio_lista || 0
  }
  
  console.log('🔍 Tipo de artículo (campoa1):', articulo.campoa1)
  console.log('🔍 Tipo de stock (campoa1):', articulo.campoa1)
  console.log('📏 Peso unitario por artículo:', articulo.peso, 'kg')
  console.log('📏 Mts2:', articulo.mts2)
}

const cerrarModalCarrito = () => {
  modalCarrito.value = {
    visible: false,
    articulo: null,
    tipo: '',
    cantidad: 1,
    peso: 0,
    superficie: 0,
    subtotal: 0
  }
}

const calcularCantidadPorSuperficie = () => {
  if (modalCarrito.value.tipo === 'A' && modalCarrito.value.articulo?.mts2 > 0 && modalCarrito.value.superficie > 0) {
    // Calcular cantidad de cajas necesarias (siempre redondear hacia arriba)
    const cajas = cajasPara(modalCarrito.value.superficie, modalCarrito.value.articulo.mts2)
    modalCarrito.value.cantidad = cajas
    
    // Calcular subtotal
    modalCarrito.value.subtotal = cajas * (modalCarrito.value.articulo.precio_lista || 0)
    
    console.log(`📦 Superficie: ${modalCarrito.value.superficie} m²`)
    console.log(`📦 M² por caja: ${modalCarrito.value.articulo.mts2}`)
    console.log(`📦 Cajas calculadas: ${cajas}`)
  }
}

const agregarAlCarrito = () => {
  if (!modalCarrito.value.articulo || modalCarrito.value.cantidad <= 0) {
    showNotification('Debe ingresar una cantidad válida', 'error')
    return
  }

  let cantidadAAgregar = modalCarrito.value.cantidad
  let superficieReal = modalCarrito.value.superficie
  
  // Validación especial para tipo A con mts2: asegurar que la superficie sea múltiplo
  if (modalCarrito.value.tipo === 'A' && modalCarrito.value.articulo.mts2 > 0 && modalCarrito.value.superficie > 0) {
    // Recalcular la cantidad de cajas necesarias para cubrir la superficie
    const cajasNecesarias = cajasPara(modalCarrito.value.superficie, modalCarrito.value.articulo.mts2)

    // Calcular la superficie real que se cubrirá (múltiplo exacto)
    superficieReal = normalizarCantidad(modalCarrito.value.articulo, cajasNecesarias * modalCarrito.value.articulo.mts2)
    
    // La cantidad a agregar es la superficie total en m² (no las cajas)
    cantidadAAgregar = superficieReal
    
    console.log(`🔧 Superficie solicitada: ${modalCarrito.value.superficie} m²`)
    console.log(`� Cajas necesarias: ${cajasNecesarias}`)
    console.log(`📏 Superficie real (múltiplo): ${superficieReal} m²`)
    console.log(`� Cantidad a agregar al carrito: ${cantidadAAgregar} m²`)
  }

  // Semáforo: bloquear sin stock o cantidad mayor al disponible
  if (!validarStock(modalCarrito.value.articulo, cantidadAAgregar)) {
    return
  }
  
  console.log('🛒 Agregando al carrito:', {
    clave: modalCarrito.value.articulo.clave,
    nombre: modalCarrito.value.articulo.nombre,
    cantidad: cantidadAAgregar,
    peso: modalCarrito.value.peso,
    superficie: superficieReal
  })
  
  // Agregar al carrito pasando la cantidad como segundo parámetro
  cart.add(modalCarrito.value.articulo, cantidadAAgregar)
  
  // Mostrar notificación personalizada
  let mensaje = `${modalCarrito.value.cantidad} unidad(es) agregada(s) al carrito`
  
  const campoa1Lower = (modalCarrito.value.articulo.campoa1 || '').toLowerCase()
  
  if (modalCarrito.value.tipo === 'A' && modalCarrito.value.superficie > 0) {
    const cajas = cajasPara(modalCarrito.value.superficie, modalCarrito.value.articulo.mts2)
    mensaje = `${superficieReal.toFixed(2)} m² agregados al carrito (${cajas} caja${cajas > 1 ? 's' : ''})`
  } else if (campoa1Lower === 'c' && modalCarrito.value.peso > 0) {
    // Para campoa1='c': mostrar cantidad de artículos y peso total
    mensaje = `${modalCarrito.value.cantidad} artículo(s) agregado(s) (${modalCarrito.value.peso} kg total)`
  } else if ((modalCarrito.value.tipo === 'C' || modalCarrito.value.tipo === 'M') && modalCarrito.value.peso > 0) {
    mensaje += ` (${modalCarrito.value.peso} kg)`
  }
  
  showNotification(mensaje, 'success')
  
  // Cerrar modal
  cerrarModalCarrito()
}

// Watch para calcular subtotal y peso cuando cambia la cantidad
watch(() => modalCarrito.value.cantidad, (newCantidad, oldCantidad) => {
  if (!modalCarrito.value.articulo || newCantidad <= 0) return

  const campoa1Lower = (modalCarrito.value.articulo.campoa1 || '').toLowerCase()

  // Si es campoa1='c', calcular el peso automáticamente (peso total = cantidad × peso_unitario)
  if (campoa1Lower === 'c') {
    const pesoUnitario = parseFloat(modalCarrito.value.articulo.peso) || 0
    modalCarrito.value.peso = newCantidad * pesoUnitario
    console.log(`⚖️ Calculando peso total: ${newCantidad} artículos × ${pesoUnitario} kg = ${modalCarrito.value.peso} kg`)
  }
  
  // SIEMPRE calcular subtotal por cantidad de artículos (no por peso)
  modalCarrito.value.subtotal = newCantidad * (modalCarrito.value.articulo.precio_lista || 0)
})

// Watch para calcular cantidad cuando cambia el peso (solo para campoa1='c')
watch(() => modalCarrito.value.peso, (newPeso, oldPeso) => {
  console.log('🔔 Watch de peso disparado:', { newPeso, oldPeso, articulo: modalCarrito.value.articulo?.clave, campoa1: modalCarrito.value.articulo?.campoa1 })
  
  if (!modalCarrito.value.articulo) {
    console.log('❌ No hay artículo en el modal')
    return
  }

  // Si es campoa1='c' (mayúscula o minúscula) y se cambió el peso manualmente
  const campoa1Lower = (modalCarrito.value.articulo.campoa1 || '').toLowerCase()
  
  if (campoa1Lower === 'c' && newPeso > 0) {
    const pesoUnitario = parseFloat(modalCarrito.value.articulo.peso) || 1
    const cantidadCalculada = newPeso / pesoUnitario
    
    console.log(`🔢 Datos del cálculo:`)
    console.log(`   Peso ingresado: ${newPeso} kg`)
    console.log(`   Peso unitario: ${pesoUnitario} kg/artículo`)
    console.log(`   Cantidad calculada: ${cantidadCalculada} artículos`)
    
    // Redondear para evitar decimales extraños
    const cantidadRedondeada = Math.round(cantidadCalculada * 100) / 100
    
    // Solo actualizar si es diferente (para evitar loops infinitos)
    if (Math.abs(modalCarrito.value.cantidad - cantidadRedondeada) > 0.01) {
      console.log(`✅ Actualizando cantidad de ${modalCarrito.value.cantidad} a ${cantidadRedondeada}`)
      modalCarrito.value.cantidad = cantidadRedondeada
      
      // El subtotal se calculará automáticamente por el watch de cantidad
    } else {
      console.log(`⏭️ No se actualiza, cantidad ya es ${cantidadRedondeada}`)
    }
  } else {
    console.log(`⏭️ No aplica cálculo. campoa1='${campoa1Lower}', peso=${newPeso}`)
  }
  
  // Para tipos C y M que NO son campoa1='c', calcular subtotal por peso
  if (campoa1Lower !== 'c' && (modalCarrito.value.tipo === 'C' || modalCarrito.value.tipo === 'M') && newPeso > 0) {
    modalCarrito.value.subtotal = newPeso * (modalCarrito.value.articulo.precio_lista || 0)
  }
})

// === CARGA RÁPIDA DESDE TARJETAS ===
const quickQuantities = ref({})

// === SUGERENCIAS ===
// Al buscar, filtrar o pasar de página se ofrece de a una y va rotando.
const giroSugerencia = ref(-1)
watch(articulos, () => { giroSugerencia.value += 1 })
const sugerenciaCompacta = computed(() =>
  Boolean(searchTerm.value) || Object.keys(filtrosActivos.value).length > 0 || currentPage.value > 1)
// Producto que está mirando o acaba de agregar: debajo se ofrece lo relacionado.
const claveMirada = ref('')
const abrirDetalle = (art) => {
  registrarProductoAbierto(art.clave, 'detalle')
  claveMirada.value = art.clave
}

const getCartItem = (articulo) => cart.items.find(item => item.articulo.clave === articulo.clave)
const isInCart = (articulo) => Boolean(getCartItem(articulo))

const getQuickStep = (articulo) => pasoCantidad(articulo)

const getQuickQuantity = (articulo) => {
  const stored = quickQuantities.value[articulo.clave]
  if (stored !== undefined && stored !== null && stored !== '') return Number(stored)
  const existing = getCartItem(articulo)
  if (existing) return Number(existing.cantidad)
  return getQuickStep(articulo)
}

const setQuickQuantity = (articulo, value) => {
  const next = normalizarCantidad(articulo, value)
  quickQuantities.value = { ...quickQuantities.value, [articulo.clave]: next }
}

const incrementQuickQuantity = (articulo) => setQuickQuantity(articulo, sumarPaso(articulo, getQuickQuantity(articulo)))
const decrementQuickQuantity = (articulo) => setQuickQuantity(articulo, restarPaso(articulo, getQuickQuantity(articulo)))

const quickQuantityHelper = (articulo) => {
  if (esM2(articulo)) {
    const mts2 = pasoCantidad(articulo)
    const cajas = cajasPara(getQuickQuantity(articulo), mts2)
    return `${cajas} caja${cajas === 1 ? '' : 's'} · ${mts2} m²/caja`
  }
  return isInCart(articulo) ? `En pedido: ${getCartItem(articulo).cantidad}` : ''
}

const quickAddToCart = (articulo) => {
  const cantidad = getQuickQuantity(articulo)
  if (!validarStock(articulo, cantidad)) {
    return
  }
  // Interés real: agregar al pedido loguea la consulta (una vez por sesión)
  logInteresPrecio(articulo)
  const existing = getCartItem(articulo)
  if (existing) {
    cart.updateQuantity(articulo.clave, cantidad)
  } else {
    cart.add(articulo, cantidad)
  }
  // La fila vuelve a leer la cantidad del pedido (y no un valor viejo del campo),
  // así un cambio desde el panel lateral también se refleja acá.
  const next = { ...quickQuantities.value }
  delete next[articulo.clave]
  quickQuantities.value = next
  claveMirada.value = articulo.clave
  showNotification(`${articulo.nombre}: ${cantidad} agregado${existing ? ' / actualizado' : ''} en el pedido`, 'success')
}

// Detectar redimensionamiento
onMounted(async () => {
  window.addEventListener('resize', () => {
    isDesktop.value = window.innerWidth >= 768
  })

  // Primero formas de pago para resolver la condición efectiva
  // (última selección o condición del cliente) y recién después
  // pedir artículos con precios correctos.
  await fetchFormasPago()
  // Link directo a un artículo (?buscar=CLAVE): precargar la búsqueda
  if (typeof route.query.buscar === 'string' && route.query.buscar) {
    syncingFromRoute = true
    searchQuery.value = route.query.buscar
    syncingFromRoute = false
  }
  await fetchArticulos()

  if (route.query.discontinuados) {
    trackArticuloView('discontinuado')
  }
  if (route.query.oferta) {
    trackArticuloView('oferta')
  }

  window.setTimeout(focusSearchInput, 150)
})

onUnmounted(() => {
  if (flushPreciosTimer) { clearTimeout(flushPreciosTimer); flushPreciosTimer = null }
  colaPrecios.clear()
})
</script>

<template>
  <div class="ui-page pb-20 xl:pb-0">
    <main class="main-content">
      <div
        class="grid items-start gap-4 transition-[grid-template-columns] duration-200"
        :class="cartSidebarCollapsed
          ? 'xl:grid-cols-[minmax(0,1fr)_68px]'
          : 'xl:grid-cols-[minmax(0,1fr)_380px]'"
      >
        <div class="min-w-0 space-y-4">
        <!-- Buscador: fijo arriba al desplazar la lista (solo el campo) -->
        <div class="product-search-sticky sticky top-0 z-10 !mb-2">
          <div class="ui-panel p-2 sm:p-2.5">
            <div class="relative">
              <span class="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-gray-500" aria-hidden="true">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                </svg>
              </span>
              <input
                ref="searchInputRef"
                v-model="searchQuery"
                type="text"
                placeholder="Clave, nombre o código..."
                enterkeyhint="search"
                inputmode="search"
                autocomplete="off"
                aria-label="Buscar productos por clave, nombre o código"
                class="block h-11 w-full rounded-lg border border-gray-300 bg-white pl-10 pr-11 text-base font-semibold text-gray-950 placeholder:text-gray-400 focus:border-red-500 focus:outline-none focus:ring-2 focus:ring-red-200"
              />
              <button
                v-if="searchQuery"
                type="button"
                aria-label="Limpiar búsqueda"
                class="absolute inset-y-0 right-0 flex w-11 items-center justify-center text-gray-500 hover:text-red-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
                @click="clearSearch"
              >
                <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>

              <!-- Autocompletado -->
              <ul
                v-if="showSuggestions && suggestions.length > 0"
                class="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-lg border border-gray-200 bg-white shadow-lg"
              >
                <li
                  v-for="sug in suggestions"
                  :key="sug.clave"
                  class="cursor-pointer border-b px-4 py-3 text-sm last:border-b-0 hover:bg-red-50"
                  @click="selectSuggestion(sug)"
                >
                  <strong>{{ sug.clave }}</strong> - {{ sug.nombre }}
                </li>
              </ul>
            </div>
          </div>
        </div>

        <!-- Filtros, condiciones y contador -->
        <header class="productos-panel ui-panel !mt-2 p-2 sm:p-2.5" aria-label="Filtros de productos">
          <!-- Filtros y acciones -->
          <div class="flex flex-wrap items-center justify-between gap-1">
            <nav class="flex flex-wrap items-center gap-1" aria-label="Filtrar productos">
              <RouterLink
                v-for="filtro in filtrosCatalogo"
                :key="filtro.label"
                :to="filtro.to"
                class="touch-target inline-flex min-h-9 items-center rounded-md border px-2 py-1 text-xs font-bold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
                :class="filtro.activo ? 'border-red-600 bg-red-600 text-white' : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'"
                :aria-current="filtro.activo ? 'page' : undefined"
              >
                {{ filtro.label }}
              </RouterLink>
            </nav>
            <div class="flex items-center gap-1.5">
              <button
                type="button"
                class="touch-target inline-flex min-h-9 items-center rounded-md border border-gray-900 bg-gray-900 px-2.5 py-1 text-xs font-bold text-white hover:bg-black focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
                @click="showQuickLoad = true"
              >
                Carga rápida
              </button>
              <button
                v-if="puedeDescargarLista"
                type="button"
                class="touch-target inline-flex min-h-9 items-center gap-1 rounded-md border border-green-700 bg-green-700 px-2.5 py-1 text-xs font-bold text-white hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-green-500"
                @click="exportToExcel"
              >
                <svg xmlns="http://www.w3.org/2000/svg" class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                Descargar lista
              </button>
            </div>
          </div>

          <!-- Condiciones que definen el precio: siempre visibles -->
          <div class="mt-1.5 flex items-center gap-2">
            <div class="min-w-0 flex-1">
              <p class="condiciones__completa truncate text-xs font-semibold text-gray-700" :title="condicionesTexto">
                {{ condicionesTexto }}
              </p>
              <p class="condiciones__pago truncate text-xs font-semibold text-gray-700" :title="selectedPaymentLabel">
                {{ selectedPaymentLabel }}
              </p>
              <p class="condiciones__entrega text-xs font-semibold text-gray-700">
                {{ entregaImpuestosTexto }}
              </p>
            </div>
            <button
              type="button"
              class="touch-target inline-flex min-h-9 shrink-0 items-center rounded-md border border-gray-300 bg-white px-2 py-0.5 text-xs font-black text-gray-800 transition hover:border-red-300 hover:bg-red-50 hover:text-red-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
              :aria-expanded="isDesktop ? (showCommercialConditions ? 'true' : 'false') : (showMobileFilters ? 'true' : 'false')"
              @click="abrirCondiciones"
            >
              Cambiar
            </button>
          </div>

          <!-- Editor de condiciones (escritorio); en móvil "Cambiar" abre el modal -->
          <div v-if="isDesktop && showCommercialConditions" class="mt-2 rounded-lg border border-gray-200 bg-gray-50 p-2">
            <div class="mb-2 flex items-center justify-between gap-3">
              <p class="text-xs font-black uppercase tracking-wide text-gray-500">Condiciones comerciales</p>
              <button type="button" class="rounded-md border border-gray-300 bg-white px-2.5 py-1 text-xs font-black text-gray-800 transition hover:border-red-300 hover:bg-red-50 hover:text-red-700" @click="showCommercialConditions = false">Listo</button>
            </div>
            <div class="grid grid-cols-1 gap-2 md:grid-cols-[minmax(280px,1.4fr)_minmax(220px,0.8fr)_minmax(260px,0.9fr)]">
              <div class="rounded-lg border border-gray-200 bg-white p-2">
                <label class="mb-1 block text-[11px] font-bold uppercase text-gray-500" for="condicion-pago-select">Condición de Pago</label>
                <select id="condicion-pago-select" v-model="condicionPago" class="ui-field border-gray-300 px-2 py-1.5 text-sm font-semibold shadow-sm" :disabled="loadingFormasPago">
                  <option v-for="fp in formasPago" :key="fp.id" :value="fp.id">
                    {{ fp.nombre }}
                    <template v-if="fp.descuento > 0"> (-{{ fp.descuento }}%)</template>
                    <template v-if="fp.punitorio > 0"> (punitorio +{{ fp.punitorio }}%)</template>
                  </option>
                </select>
                <p v-if="loadingFormasPago" class="mt-1 text-xs text-gray-500">Cargando...</p>
              </div>
              <div class="rounded-lg border border-gray-200 bg-white p-2">
                <span class="mb-1 block text-[11px] font-bold uppercase text-gray-500">Modalidad</span>
                <div class="grid grid-cols-2 gap-1 rounded-lg bg-gray-50 p-1">
                  <button type="button" class="rounded-md px-2 py-1.5 text-xs font-bold transition" :class="modalidad === 'retira' ? 'bg-red-600 text-white shadow-sm' : 'text-gray-600 hover:bg-gray-100'" @click="modalidad = 'retira'">Retira</button>
                  <button type="button" class="rounded-md px-2 py-1.5 text-xs font-bold transition" :class="modalidad === 'reparto' ? 'bg-red-600 text-white shadow-sm' : 'text-gray-600 hover:bg-gray-100'" @click="modalidad = 'reparto'">Reparto</button>
                </div>
              </div>
              <div class="rounded-lg border border-gray-200 bg-white p-2">
                <span class="mb-1 block text-[11px] font-bold uppercase text-gray-500">Precio</span>
                <div class="grid grid-cols-2 gap-1 rounded-lg bg-gray-50 p-1">
                  <button type="button" class="rounded-md px-2 py-1.5 text-xs font-bold transition" :class="conImpuestos ? 'bg-red-600 text-white shadow-sm' : 'text-gray-600 hover:bg-gray-100'" @click="conImpuestos = true">Con impuestos</button>
                  <button type="button" class="rounded-md px-2 py-1.5 text-xs font-bold transition" :class="!conImpuestos ? 'bg-red-600 text-white shadow-sm' : 'text-gray-600 hover:bg-gray-100'" @click="conImpuestos = false">Sin impuestos</button>
                </div>
              </div>
            </div>
          </div>

          <!-- Contador de resultados -->
          <p class="mt-1 truncate text-xs font-bold text-gray-600" :title="resultsSummary" aria-live="polite">
            {{ resultsSummary }}
          </p>
        </header>

        <!-- Sorteo: tira fina en celular, después del encabezado -->
        <div class="xl:hidden">
          <PromoAniversario variant="side" />
        </div>

        <!-- Para vos: reposición, afines y ofertas (se carga cuando están las condiciones) -->
        <SugerenciasCompra
          v-if="giroSugerencia >= 0"
          origen="comprar"
          titulo="Para vos"
          :compacto="sugerenciaCompacta"
          :giro="giroSugerencia"
          :modalidad="modalidad"
          :con-impuestos="conImpuestos"
          :condicion-pago="condicionPago"
        />

        <!-- Mensaje de error -->
        <div v-if="error" class="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-semibold text-red-800" role="alert">
          {{ error }}
        </div>

        <!-- Cargando -->
        <LoadingState v-if="loading && articulos.length === 0" label="Cargando artículos..." />

        <!-- Lista compacta de productos -->
        <ul v-else-if="articulos.length > 0" class="product-list ui-panel divide-y divide-gray-200" aria-label="Productos">
          <li v-for="art in articulos" :key="art.clave">
            <ProductRow
              :articulo="art"
              :nombre-html="highlightMatch(art.nombre)"
              :clave-html="highlightMatch(art.clave)"
              :estado-stock="getEstadoStock(art)"
              :oferta-vence="art.oferta === 'S' ? formatDate(getOfferExpiry(art)) : ''"
              :ultima-actualizacion="formatDate(art.ultact)"
              :precio-texto="art.precio_lista ? formatCurrency(art.precio_lista) : ''"
              :cantidad="getQuickQuantity(art)"
              :en-pedido="getCartItem(art)?.cantidad ?? null"
              @open-image="openImageModal(art)"
              @open-detail="abrirDetalle(art)"
              @toggle-favorite="toggleFavorite(art)"
              @decrement="decrementQuickQuantity(art)"
              @increment="incrementQuickQuantity(art)"
              @set-cantidad="setQuickQuantity(art, $event)"
              @retry-price="reintentarPrecio(art)"
              @add="quickAddToCart(art)"
            />
            <SugerenciasCompra
              v-if="claveMirada === art.clave"
              origen="relacionado"
              titulo="Otros clientes también llevaron"
              :clave="art.clave"
              :modalidad="modalidad"
              :con-impuestos="conImpuestos"
              :condicion-pago="condicionPago"
              @cerrar="claveMirada = ''"
            />
          </li>
        </ul>

        <!-- Sin resultados -->
        <EmptyState
          v-else-if="!loading && estadoVacio"
          :title="estadoVacio.title"
          :description="estadoVacio.description"
        >
          <template #actions>
            <ActionButton type="button" variant="secondary" @click="verTodos">
              Ver todos
            </ActionButton>
          </template>
        </EmptyState>
        <EmptyState
          v-else-if="!loading"
          title="No se encontraron artículos"
          description="Probá con otra clave, limpiá la búsqueda o revisá los filtros activos."
        >
          <template #actions>
            <ActionButton type="button" variant="secondary" @click="clearSearch">
              Limpiar búsqueda
            </ActionButton>
          </template>
        </EmptyState>

        <!-- Pie: productos por página junto a la paginación -->
        <div v-if="!loading && totalItems > 0" class="flex flex-col gap-3 rounded-lg border border-gray-200 bg-white p-3 shadow-sm lg:flex-row lg:items-center lg:justify-between">
          <div class="flex flex-wrap items-center gap-3">
            <label class="flex items-center gap-2 text-sm font-semibold text-gray-700">
              <span>Productos por página</span>
              <select
                :value="pageSize"
                class="ui-field w-auto px-2 py-1.5 text-sm"
                @change="updatePageSize($event.target.value)"
              >
                <option v-for="size in pageSizeOptions" :key="size" :value="size">
                  {{ size }}
                </option>
              </select>
            </label>
            <span class="text-xs font-semibold text-gray-500">Mostrando {{ pageStartItem }}–{{ pageEndItem }} de {{ totalItems }}</span>
          </div>

          <nav v-if="totalPages > 1" class="flex flex-wrap items-center gap-1.5" aria-label="Paginación de productos">
            <button type="button" :disabled="currentPage === 1" class="rounded border border-gray-300 px-3 py-2 text-sm hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-75" @click="changePage(1)">Primero</button>
            <button type="button" :disabled="currentPage === 1" class="rounded border border-gray-300 px-3 py-2 text-sm hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-75" @click="changePage(currentPage - 1)">Anterior</button>
            <template v-for="item in paginationItems" :key="item.value">
              <span v-if="item.type === 'ellipsis'" class="px-1 py-2 text-sm font-medium text-gray-500">...</span>
              <button v-else type="button" class="rounded border px-3 py-2 text-sm font-medium transition" :class="item.value === currentPage ? 'border-red-600 bg-red-600 text-white' : 'border-gray-300 hover:bg-gray-100'" @click="changePage(item.value)">
                {{ item.value }}
              </button>
            </template>
            <button type="button" :disabled="currentPage === totalPages" class="rounded border border-gray-300 px-3 py-2 text-sm hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-75" @click="changePage(currentPage + 1)">Siguiente</button>
            <button type="button" :disabled="currentPage === totalPages" class="rounded border border-gray-300 px-3 py-2 text-sm hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-75" @click="changePage(totalPages)">Última</button>
          </nav>
        </div>
      </div>

        <div class="hidden min-w-0 self-start xl:sticky xl:top-4 xl:block">
          <OrderSidebar v-model:collapsed="cartSidebarCollapsed" />
          <div v-if="!cartSidebarCollapsed" class="mt-4">
            <PromoAniversario variant="side" />
          </div>
        </div>
      </div>

      <QuickLoadPanel
        v-model:open="showQuickLoad"
        :modalidad="modalidad"
        :con-impuestos="conImpuestos"
        :condicion-pago="condicionPago"
        @added="showNotification($event, 'success')"
      />

      <!-- Modal de filtros (móvil) -->
      <div
        v-if="showMobileFilters && !isDesktop"
        class="fixed inset-0 z-50 flex flex-col bg-white"
      >
        <div class="flex justify-between items-center p-4 border-b bg-gray-50">
          <h3 class="text-lg font-medium text-gray-900">Filtros</h3>
          <button @click="closeFilterModal" class="text-gray-500 hover:text-gray-700">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div class="flex-1 overflow-y-auto p-4 space-y-6">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Condición de Pago</label>
            <select
              v-model="condicionPago"
              class="w-full px-3 py-2 border border-gray-300 rounded text-sm"
              :disabled="loadingFormasPago"
            >
              <option v-for="fp in formasPago" :key="fp.id" :value="fp.id">
                {{ fp.nombre }}
                <span v-if="fp.descuento > 0" class="text-red-600 text-xs">(-{{ fp.descuento }}%)</span>
                <span v-if="fp.punitorio > 0" class="text-red-600 text-xs">(punitorio +{{ fp.punitorio }}%)</span>
              </option>
            </select>
            <p v-if="loadingFormasPago" class="text-xs text-gray-500 mt-1">Cargando...</p>
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Modalidad</label>
            <select v-model="modalidad" class="w-full px-3 py-2 border border-gray-300 rounded text-sm">
              <option value="retira">Retira</option>
              <option value="reparto">Reparto</option>
            </select>
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1">Precio</label>
            <select v-model="conImpuestos" class="w-full px-3 py-2 border border-gray-300 rounded text-sm">
              <option :value="true">Con impuestos</option>
              <option :value="false">Sin impuestos</option>
            </select>
          </div>
        </div>
        <div class="p-4 border-t bg-gray-50">
          <button
            @click="applyFilters"
            class="ui-button ui-button-primary w-full px-4 py-2 text-sm"
          >
            Aplicar filtros
          </button>
        </div>
      </div>

      <!-- Modal de imagen -->
      <div
        v-if="showImageModal && selectedArticulo"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/80"
        @click="closeImageModal"
      >
        <div
          class="relative max-w-2xl w-full bg-white rounded-lg shadow-2xl p-6"
          @click.stop
        >
          <button
            @click="closeImageModal"
            class="absolute top-4 right-4 z-10 text-white bg-black/40 hover:bg-black/60 rounded-full p-2 transition"
          >
            <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>

          <div class="flex flex-col items-center text-center">
            <img
              :src="selectedArticulo.imagen"
              :alt="'Imagen de ' + selectedArticulo.nombre"
              class="max-w-full max-h-96 object-contain rounded-lg border product-photo mb-4"
            />
            <h3 class="text-2xl font-bold text-gray-900">{{ selectedArticulo.nombre }}</h3>
            <p class="text-lg text-gray-600">Clave: {{ selectedArticulo.clave }}</p>
            <p class="text-base text-gray-500">Unidad: {{ selectedArticulo.unidad }} | Peso: {{ selectedArticulo.peso }} kg</p>
            <p class="text-xl font-semibold text-gray-800 mt-2">
              Precio: {{ formatCurrency(selectedArticulo.precio_lista) }}
            </p>
          </div>
        </div>
      </div>

      <!-- El modal de ofertas fue eliminado -->

      <!-- Toast Notifications -->
      <transition-group
        tag="div"
        name="toast"
        class="fixed top-4 right-4 space-y-2 z-50 max-w-sm w-full"
      >
        <div
          v-for="toast in toasts"
          :key="toast.id"
          :class="{
            'bg-red-700': toast.type === 'error',
            'bg-red-600': toast.type === 'info',
            'bg-green-600': toast.type === 'success',
          }"
          class="px-5 py-3 rounded-lg shadow-lg text-white text-sm flex items-center gap-2 animate-in slide-in-from-top-2 duration-300"
          @click="removeToast(toast.id)"
        >
          <svg v-if="toast.type === 'error'" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 20c-.77 1.333.192 3 1.732 3z" />
          </svg>

          <svg v-else-if="toast.type === 'success'" class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
          </svg>

          <svg v-else class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>

          <span>{{ toast.message }}</span>
          <button class="ml-auto hover:bg-white/20 rounded p-1" @click.stop="removeToast(toast.id)">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      </transition-group>

    <!-- Botón de Carrito Flotante (Arrastrable) -->
    <MobileOrderDrawer />

    <!-- Modal de Agregar al Carrito -->
    <div v-if="modalCarrito.visible" class="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-3 sm:p-4" @click.self="cerrarModalCarrito">
      <div class="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-lg bg-white shadow-2xl">
        <div class="flex items-start justify-between gap-4 border-b border-gray-200 px-5 py-4 sm:px-6">
          <div>
            <p class="text-xs font-bold uppercase tracking-wide text-red-700">Venta rápida</p>
            <h3 class="mt-1 text-xl font-bold text-gray-950 sm:text-2xl">Agregar al carrito</h3>
            <p class="mt-1 text-sm text-gray-600">Revisá la cantidad antes de confirmar.</p>
          </div>
          <button @click="cerrarModalCarrito" class="rounded-lg p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700" aria-label="Cerrar modal">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div class="overflow-y-auto px-5 py-5 sm:px-6">
          <!-- Información del Artículo -->
          <div class="rounded-lg border border-red-100 bg-red-50/70 p-4">
            <div class="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div class="min-w-0">
                <p class="text-xs font-bold uppercase tracking-wide text-red-700">Producto seleccionado</p>
                <p class="mt-2 text-lg font-bold leading-snug text-gray-950">{{ modalCarrito.articulo?.nombre }}</p>
                <div class="mt-3 flex flex-wrap gap-2 text-xs font-semibold text-gray-700">
                  <span class="rounded-md border border-gray-200 bg-white px-2.5 py-1">Clave {{ modalCarrito.articulo?.clave }}</span>
                  <span v-if="modalCarrito.tipo" class="rounded-md border border-gray-200 bg-white px-2.5 py-1">Tipo {{ modalCarrito.tipo }}</span>
                </div>
                <div class="mt-3">
                  <StockBadge
                    :estado="getEstadoStock(modalCarrito.articulo)"
                  />
                </div>
              </div>
              <div class="shrink-0 rounded-lg bg-white px-4 py-3 text-left shadow-sm sm:text-right">
                <p class="text-xs font-semibold uppercase text-gray-500">Precio lista</p>
                <p class="mt-1 text-2xl font-black text-red-700">${{ formatCurrency(modalCarrito.articulo?.precio_lista) }}</p>
              </div>
            </div>
          </div>

          <!-- Formulario según tipo de artículo -->
          <div class="mt-5 space-y-4">
            <!-- campoa1='c' o 'C': Artículos que se venden por peso (pero precio por cantidad) -->
            <div v-if="modalCarrito.articulo?.campoa1?.toLowerCase() === 'c'" class="rounded-lg border border-gray-200 bg-white p-4">
              <div class="mb-4 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2">
                <p class="text-sm font-semibold text-blue-950">
                  Peso por artículo: {{ modalCarrito.articulo.peso }} kg
                </p>
                <p class="mt-1 text-xs text-blue-800">
                  Podés ingresar cantidad o peso total; el sistema calcula el otro dato.
                </p>
              </div>

              <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label class="block">
                  <span class="text-sm font-bold text-gray-800">Cantidad de artículos</span>
                  <input
                    v-model.number="modalCarrito.cantidad"
                    type="number"
                    min="1"
                    step="1"
                    class="mt-1 w-full rounded-lg border border-gray-300 bg-white px-4 py-3 text-base font-semibold text-gray-950 shadow-sm transition focus:border-red-600 focus:outline-none focus:ring-4 focus:ring-red-100"
                    placeholder="Ej: 10"
                  >
                </label>

                <label class="block">
                  <span class="text-sm font-bold text-gray-800">Peso total</span>
                  <input
                    v-model.number="modalCarrito.peso"
                    type="number"
                    min="0"
                    :step="modalCarrito.articulo.peso"
                    class="mt-1 w-full rounded-lg border border-gray-300 bg-white px-4 py-3 text-base font-semibold text-gray-950 shadow-sm transition focus:border-red-600 focus:outline-none focus:ring-4 focus:ring-red-100"
                    placeholder="Kg"
                  >
                </label>
              </div>

              <p class="mt-3 rounded-lg bg-gray-50 px-3 py-2 text-sm text-gray-700">
                <span class="font-semibold">Resumen:</span>
                <span class="font-bold text-gray-950">{{ modalCarrito.cantidad }} artículo(s)</span>
                =
                <span class="font-bold text-gray-950">{{ modalCarrito.peso }} kg</span>
              </p>
            </div>

            <!-- Tipo C o M (que NO sean campoa1='c'): Cantidad y Peso -->
            <div v-else-if="(modalCarrito.tipo === 'C' || modalCarrito.tipo === 'M') && modalCarrito.articulo?.campoa1?.toLowerCase() !== 'c'" class="rounded-lg border border-gray-200 bg-white p-4">
              <p class="mb-3 text-sm font-semibold text-gray-600">Completá cantidad y peso para calcular el total.</p>
              <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label class="block">
                  <span class="text-sm font-bold text-gray-800">Cantidad</span>
                  <input
                    v-model.number="modalCarrito.cantidad"
                    type="number"
                    min="1"
                    step="1"
                    class="mt-1 w-full rounded-lg border border-gray-300 bg-white px-4 py-3 text-base font-semibold text-gray-950 shadow-sm transition focus:border-red-600 focus:outline-none focus:ring-4 focus:ring-red-100"
                    placeholder="Unidades"
                  >
                </label>

                <label class="block">
                  <span class="text-sm font-bold text-gray-800">Peso</span>
                  <input
                    v-model.number="modalCarrito.peso"
                    type="number"
                    min="0"
                    step="0.01"
                    class="mt-1 w-full rounded-lg border border-gray-300 bg-white px-4 py-3 text-base font-semibold text-gray-950 shadow-sm transition focus:border-red-600 focus:outline-none focus:ring-4 focus:ring-red-100"
                    placeholder="Kg"
                  >
                </label>
              </div>
            </div>

            <!-- Tipo A con mts2: Superficie -->
            <div v-if="modalCarrito.tipo === 'A' && modalCarrito.articulo?.mts2 > 0" class="rounded-lg border border-gray-200 bg-white p-4">
              <label class="block">
                <span class="text-sm font-bold text-gray-800">Superficie a cubrir</span>
                <input
                  v-model.number="modalCarrito.superficie"
                  @input="calcularCantidadPorSuperficie"
                  type="number"
                  min="0"
                  step="0.01"
                  class="mt-1 w-full rounded-lg border border-gray-300 bg-white px-4 py-3 text-base font-semibold text-gray-950 shadow-sm transition focus:border-red-600 focus:outline-none focus:ring-4 focus:ring-red-100"
                  placeholder="m2"
                >
              </label>

              <div class="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div class="rounded-lg bg-gray-50 px-3 py-2">
                  <p class="text-xs font-semibold uppercase text-gray-500">m2 por caja</p>
                  <p class="text-lg font-bold text-gray-950">{{ modalCarrito.articulo.mts2 }}</p>
                </div>
                <div class="rounded-lg bg-gray-50 px-3 py-2">
                  <p class="text-xs font-semibold uppercase text-gray-500">Cajas necesarias</p>
                  <p class="text-lg font-bold text-gray-950">{{ modalCarrito.cantidad }}</p>
                </div>
              </div>
            </div>

            <!-- Tipo A sin mts2 o tipo normal -->
            <div v-if="(modalCarrito.tipo === 'A' && modalCarrito.articulo?.mts2 <= 0) || (!modalCarrito.tipo || (modalCarrito.tipo !== 'C' && modalCarrito.tipo !== 'M' && modalCarrito.tipo !== 'A'))" class="rounded-lg border border-gray-200 bg-white p-4">
              <label class="block">
                <span class="text-sm font-bold text-gray-800">Cantidad</span>
                <input
                  v-model.number="modalCarrito.cantidad"
                  type="number"
                  min="1"
                  step="1"
                  class="mt-1 w-full rounded-lg border border-gray-300 bg-white px-4 py-3 text-base font-semibold text-gray-950 shadow-sm transition focus:border-red-600 focus:outline-none focus:ring-4 focus:ring-red-100"
                  placeholder="Unidades"
                >
              </label>
              <p class="mt-2 text-xs text-gray-500">Usá enteros para artículos por unidad.</p>
            </div>
          </div>
        </div>

        <div class="border-t border-gray-200 bg-gray-50 px-5 py-4 sm:px-6">
          <div class="mb-4 flex items-center justify-between rounded-lg border border-gray-200 bg-white px-4 py-3">
            <div>
              <p class="text-xs font-semibold uppercase text-gray-500">Subtotal estimado</p>
              <p class="text-xs text-gray-500">Se confirma con las condiciones vigentes.</p>
            </div>
            <span class="text-2xl font-black text-gray-950">${{ formatCurrency(modalCarrito.subtotal) }}</span>
          </div>

          <div class="flex flex-col-reverse gap-3 sm:flex-row">
            <button
              @click="cerrarModalCarrito"
              class="inline-flex flex-1 items-center justify-center rounded-lg border border-gray-300 bg-white px-5 py-3 text-base font-bold text-gray-800 shadow-sm transition hover:border-gray-400 hover:bg-gray-100 focus:outline-none focus:ring-4 focus:ring-gray-200"
            >
              Cancelar
            </button>
            <button
              @click="agregarAlCarrito"
              :disabled="!modalCarrito.cantidad || modalCarrito.cantidad <= 0"
              class="inline-flex flex-1 items-center justify-center rounded-lg border border-red-700 bg-red-700 px-5 py-3 text-base font-bold text-white shadow-lg shadow-red-900/20 transition hover:border-red-800 hover:bg-red-800 focus:outline-none focus:ring-4 focus:ring-red-200 disabled:cursor-not-allowed disabled:border-gray-300 disabled:bg-gray-300 disabled:text-gray-600 disabled:shadow-none"
            >
              Agregar al carrito
            </button>
          </div>
        </div>
      </div>
    </div>

    </main>
  </div>
</template>

<style scoped>
/* La lista define el ancho real disponible para cada fila: las filas la consultan
   con container queries en vez de @media del viewport (el menú lateral cambia el ancho). */
.product-list {
  container-type: inline-size;
  container-name: product-list;
}

/* Condiciones del precio: una línea cuando entra, dos renglones cuando no. */
.productos-panel {
  container-type: inline-size;
  container-name: productos-panel;
}
.condiciones__pago,
.condiciones__entrega {
  display: none;
}
@container productos-panel (max-width: 560px) {
  .condiciones__completa { display: none; }
  .condiciones__pago { display: block; }
  .condiciones__entrega { display: block; }
}

/* Área táctil: 36 px en celular, 30 px en escritorio. */
@media (min-width: 768px) {
  .touch-target {
    min-height: 30px;
  }
}

/* Celular: los cinco filtros se envuelven (sin scroll horizontal de la
   página) y el encabezado no supera 260 px de alto a 390 px de ancho. */
@media (max-width: 480px) {
  .productos-panel {
    max-height: 260px;
    overflow-x: hidden;
    overflow-y: auto;
  }
}

/* Animaciones para toast */
.toast-enter-active, .toast-leave-active {
  transition: all 0.3s ease;
}
.toast-enter-from, .toast-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}
</style>
