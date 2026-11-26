import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { router } from './router'
import { useSession } from './stores/session'
import { useUI } from './stores/ui'
import { connect, on } from './realtime/socket'
import './styles/main.css'

async function start() {
  const app = createApp(App)
  const pinia = createPinia()
  app.use(pinia)

  const ui = useUI()
  ui.apply() // bundled default tokens first, so nothing renders unstyled

  const session = useSession()
  try {
    await session.load()
  } catch {
    /* render anyway; the router sends guests to login */
  }
  await ui.load(session.branch)
  if (session.boot && !session.boot.is_guest) {
    connect(session.boot.site_name, session.boot.socketio_port)
    ui.listen(() => session.branch)
    on('connect_error', () => undefined)
  }

  app.use(router)
  await router.isReady().catch(() => undefined)
  app.mount('#app')
}

start()
