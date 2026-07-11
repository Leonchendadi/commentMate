import { createRouter, createWebHistory } from 'vue-router'
import CustomerView from '../views/CustomerView.vue'
import DoneView from '../views/DoneView.vue'
import FrontdeskView from '../views/FrontdeskView.vue'
import LoginView from '../views/LoginView.vue'
import QrCodeView from '../views/QrCodeView.vue'
import { hasSession } from '../api'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/login', name: 'login', component: LoginView },
    { path: '/', name: 'frontdesk', component: FrontdeskView, meta: { requiresAuth: true } },
    { path: '/qrcode/:qrId', name: 'qrcode', component: QrCodeView, meta: { requiresAuth: true } },
    { path: '/customer/:qrId', name: 'customer', component: CustomerView },
    { path: '/done', name: 'done', component: DoneView },
  ],
})

router.beforeEach(async (to) => {
  if (to.meta.requiresAuth && !(await hasSession())) {
    return { name: 'login' }
  }
  if (to.name === 'login' && (await hasSession())) {
    return { name: 'frontdesk' }
  }
  return true
})

export default router
