import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useSession } from '@/stores/session'
import { useUI } from '@/stores/ui'
import { NAV } from '@/nav'

const routes: RouteRecordRaw[] = [
  { path: '/', name: 'dashboard', component: () => import('@/views/Dashboard.vue'), meta: { key: 'dashboard' } },
  {
    path: '/appointments',
    name: 'appointments',
    component: () => import('@/views/Appointments.vue'),
    meta: { key: 'appointments' },
  },
  {
    path: '/reception',
    name: 'reception',
    component: () => import('@/views/Reception.vue'),
    meta: { key: 'reception' },
  },
  { path: '/patients', name: 'patients', component: () => import('@/views/Patients.vue'), meta: { key: 'patients' } },
  {
    path: '/patients/:name',
    name: 'patient',
    component: () => import('@/views/PatientProfile.vue'),
    meta: { key: 'patients' },
    props: true,
  },
  {
    path: '/consult/:name?',
    name: 'consult',
    component: () => import('@/views/Consultation.vue'),
    meta: { key: 'consult' },
    props: true,
  },
  { path: '/billing', name: 'billing', component: () => import('@/views/Billing.vue'), meta: { key: 'billing' } },
  { path: '/pharmacy', name: 'pharmacy', component: () => import('@/views/Pharmacy.vue'), meta: { key: 'pharmacy' } },
  { path: '/lab', name: 'lab', component: () => import('@/views/Lab.vue'), meta: { key: 'lab' } },
  { path: '/reports', name: 'reports', component: () => import('@/views/Reports.vue'), meta: { key: 'reports' } },
  {
    path: '/master-ui',
    name: 'master-ui',
    component: () => import('@/views/MasterUI.vue'),
    meta: { key: 'master-ui' },
  },
  { path: '/settings', name: 'settings', component: () => import('@/views/Settings.vue'), meta: { key: 'settings' } },
  {
    path: '/book',
    name: 'book',
    component: () => import('@/views/PublicBooking.vue'),
    meta: { public: true, bare: true },
  },
  {
    path: '/portal',
    name: 'portal',
    component: () => import('@/views/Portal.vue'),
    meta: { portal: true, bare: true },
  },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFound.vue') },
]

export const router = createRouter({
  history: createWebHistory('/clinic/'),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  const session = useSession()
  const ui = useUI()
  if (to.meta.public) return true
  if (session.isGuest) {
    window.location.href = `/login?redirect-to=${encodeURIComponent('/clinic' + to.fullPath)}`
    return false
  }
  if (to.meta.portal) return session.boot?.is_portal || session.isAdmin ? true : { name: 'dashboard' }
  if (!session.boot?.is_staff) return session.boot?.is_portal ? { name: 'portal' } : { name: 'not-found' }
  if (to.name === 'dashboard' && to.query.landing !== 'no') {
    const landing = ui.config.layout?.landing_route
    if (landing && landing !== '/' && !sessionStorageFlag()) {
      setSessionFlag()
      return landing
    }
  }
  const key = to.meta.key as string | undefined
  const item = key ? NAV.find((n) => n.key === key) : undefined
  if (item && item.roles.length && !session.hasRole(...item.roles))
    return { name: 'dashboard', query: { landing: 'no' } }
  return true
})

function sessionStorageFlag(): boolean {
  try {
    return sessionStorage.getItem('clinic_hub.landed') === '1'
  } catch {
    return true
  }
}
function setSessionFlag(): void {
  try {
    sessionStorage.setItem('clinic_hub.landed', '1')
  } catch {
    /* storage unavailable */
  }
}
