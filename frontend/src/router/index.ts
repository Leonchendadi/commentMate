import { createRouter, createWebHistory } from 'vue-router'
import CustomerView from '../views/CustomerView.vue'
import DoneView from '../views/DoneView.vue'
import FrontdeskView from '../views/FrontdeskView.vue'
import QrCodeView from '../views/QrCodeView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'frontdesk', component: FrontdeskView },
    { path: '/qrcode/:qrId', name: 'qrcode', component: QrCodeView },
    { path: '/customer/:qrId', name: 'customer', component: CustomerView },
    { path: '/done', name: 'done', component: DoneView },
  ],
})

export default router
