// frontend/src/router/index.js
import { createRouter, createWebHistory } from 'vue-router'
import Swal from 'sweetalert2'
import { useAuthStore } from '@/stores/auth'

// Lazy loading de todos los componentes para mejor rendimiento
const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/Login.vue'),
    meta: { layout: 'auth' }
  },
  {
    path: '/recuperar/:uid/:token',
    name: 'recuperar-password',
    component: () => import('@/views/RecuperarPassword.vue'),
    meta: { layout: 'auth' }
  },
  {
    path: '/activar',
    name: 'activar-cuenta',
    component: () => import('@/views/ActivarCuenta.vue'),
    meta: { layout: 'auth' }
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/Dashboard.vue'),
    meta: { requiresAuth: true }
  },
  { 
    path: '/profile', 
    component: () => import('@/views/UserProfile.vue'), 
    meta: { requiresAuth: true } 
  },
  { 
    path: '/productos', 
    component: () => import('@/views/ArticulosView.vue'), 
    meta: { requiresAuth: true } 
  },
  { 
    path: '/carrito', 
    component: () => import('@/views/CarritoView.vue'), 
    meta: { requiresAuth: true } 
  },
  {
    path: '/revisar-pedido',
    name: 'revisar-pedido',
    redirect: '/carrito',
    meta: { requiresAuth: true }
  },
  { 
    path: '/pedidos', 
    component: () => import('@/views/PedidosView.vue'), 
    meta: { requiresAuth: true } 
  },
  { 
    path: '/comprobantes', 
    name: 'comprobantes',
    component: () => import('@/views/ComprobantesView.vue'), 
    meta: { requiresAuth: true } 
  },
  {
    path: '/bot-test',
    name: 'bot-test',
    component: () => import('@/views/BotTestChat.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/bot-report',
    name: 'staff-bot-report',
    component: () => import('@/views/StaffBotReport.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  { 
    path: '/pedido-confirmado/:id?', 
    name: 'pedido-confirmado',
    component: () => import('@/views/PedidoConfirmado.vue'), 
    meta: { requiresAuth: true } 
  },
  {
    path: '/staff-dashboard',
    name: 'staff-dashboard',
    component: () => import('@/views/StaffDashboard.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff-carritos',
    name: 'staff-carritos',
    component: () => import('@/views/StaffCarritosView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/destacados',
    name: 'staff-destacados',
    component: () => import('@/views/StaffDestacadosView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/ocultos',
    name: 'staff-ocultos',
    component: () => import('@/views/StaffOcultosView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/tracking',
    name: 'staff-tracking',
    component: () => import('@/views/StaffTracking.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/pedidos',
    name: 'staff-pedidos',
    component: () => import('@/views/staff/StaffPedidosView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/clientes',
    name: 'staff-clientes',
    component: () => import('@/views/staff/StaffClientesView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    // Antes que /staff/clientes/:id para que "inactivos" no se lea como id.
    path: '/staff/clientes/inactivos',
    name: 'staff-clientes-inactivos',
    component: () => import('@/views/staff/StaffInactivosView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/clientes/:id',
    name: 'staff-cliente',
    component: () => import('@/views/staff/StaffClienteView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/actividad',
    name: 'staff-actividad',
    component: () => import('@/views/staff/StaffActividadView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/staff/estadisticas',
    name: 'staff-estadisticas',
    component: () => import('@/views/staff/StaffEstadisticasView.vue'),
    meta: { requiresAuth: true, requiresStaff: true }
  },
  {
    path: '/',
    redirect: '/productos'
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

// Guardia de navegación
router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()

  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    // Guardar destino para volver después del login (links de mails, etc.)
    next({ path: '/login', query: { redirect: to.fullPath } })
  } else if (to.name === 'dashboard' && authStore.isAuthenticated && !authStore.user?.is_staff) {
    next('/productos')
  } else if (to.meta.requiresStaff && (!authStore.isAuthenticated || !authStore.user || !authStore.user.is_staff)) {
    // If route requires staff and user is not authenticated or not staff
    Swal.fire({ icon: 'error', title: 'Acceso denegado', text: 'Solo el personal autorizado puede acceder a esta área.' })
    next('/productos'); // Redirect to the main buying surface
  } else if (to.name === 'login' && authStore.isAuthenticated) {
    next(safeRedirect(to.query.redirect) || '/productos')
  } else if (to.name === 'activar-cuenta' && authStore.isAuthenticated) {
    next('/productos')
  } else {
    next()
  }
})

// Solo rutas internas (evita open redirect vía ?redirect=)
function safeRedirect(value) {
  if (typeof value === 'string' && value.startsWith('/') && !value.startsWith('//')) {
    return value
  }
  return null
}

export default router
