<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import PatientPicker from '@/components/PatientPicker.vue'
import { useSession } from '@/stores/session'
import { useUI } from '@/stores/ui'
import { visibleNav } from '@/nav'
import { useShortcuts } from '@/composables/useRealtime'
import { t } from '@/i18n'

const session = useSession()
const ui = useUI()
const route = useRoute()
const router = useRouter()
const menuOpen = ref(false)
const mobileNav = ref(false)
const searchEl = ref<HTMLElement | null>(null)

const items = computed(() => visibleNav(session.hasRole, session.feature, ui.hiddenMenu))
const topbar = computed(() => ui.config.layout?.nav_style === 'topbar')
const collapsed = computed(() => ui.sidebarCollapsed)
const logo = computed(
  () => (ui.mode === 'dark' ? ui.config.branding?.logo_dark : ui.config.branding?.logo_light) || null,
)
const initials = computed(() =>
  (session.boot?.full_name || session.boot?.user || '?')
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('')
    .toUpperCase(),
)

function isActive(path: string) {
  return path === '/' ? route.path === '/' : route.path.startsWith(path)
}
function openPatient(hit: { name: string }) {
  router.push(`/patients/${encodeURIComponent(hit.name)}`)
}
async function toggleMode() {
  const next = ui.mode === 'dark' ? 'Light' : 'Dark'
  await ui.setPreference(next)
}
async function changeBranch(e: Event) {
  session.setBranch((e.target as HTMLSelectElement).value)
  await ui.load(session.branch)
}

let pendingG = false
useShortcuts({
  '/': () => searchEl.value?.querySelector('input')?.focus(),
  'mod+k': () => searchEl.value?.querySelector('input')?.focus(),
  g: () => {
    pendingG = true
    setTimeout(() => (pendingG = false), 800)
  },
  ...Object.fromEntries(
    'dapcbr'.split('').map((k) => [
      k,
      () => {
        if (!pendingG) return
        const item = items.value.find((i) => i.shortcut === `g ${k}`)
        if (item) router.push(item.path)
        pendingG = false
      },
    ]),
  ),
})
</script>

<template>
  <div class="flex min-h-screen" :class="topbar ? 'flex-col' : 'flex-row'">
    <a
      href="#main"
      class="ch-sr focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-[70] focus:rounded focus:bg-surface focus:px-3 focus:py-2"
    >
      {{ t('Skip to content') }}
    </a>

    <!-- Left rail -->
    <nav
      v-if="!topbar"
      :aria-label="t('Main')"
      class="sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-surface md:flex"
      :class="collapsed ? 'w-[4.5rem]' : 'w-60'"
    >
      <div class="flex items-center gap-3 px-4 py-5">
        <img v-if="logo" :src="logo" alt="" class="h-8 w-8 rounded object-contain" />
        <span
          v-else
          class="grid h-8 w-8 place-items-center rounded bg-primary font-heading text-on-primary"
          aria-hidden="true"
          >{{ ui.clinicName[0] }}</span
        >
        <span v-if="!collapsed" class="truncate font-heading text-lg">{{ ui.clinicName }}</span>
      </div>
      <ul class="flex-1 space-y-0.5 overflow-y-auto px-2">
        <li v-for="item in items" :key="item.key">
          <RouterLink
            :to="item.path"
            class="group relative flex items-center gap-3 rounded-sm px-3 font-medium"
            :class="isActive(item.path) ? 'bg-primary/10 text-primary' : 'text-muted hover:bg-text/5 hover:text-text'"
            :style="{ minHeight: 'var(--touch)' }"
            :aria-current="isActive(item.path) ? 'page' : undefined"
            :title="collapsed ? t(item.label) : undefined"
          >
            <span
              v-if="isActive(item.path)"
              class="absolute -left-2 top-2 bottom-2 w-1 rounded-full bg-primary"
              aria-hidden="true"
            />
            <Icon :name="item.icon" :size="19" />
            <span v-if="!collapsed" class="truncate">{{ t(item.label) }}</span>
          </RouterLink>
        </li>
      </ul>
      <button
        class="m-2 flex items-center gap-3 rounded-sm px-3 py-2 text-sm text-muted hover:bg-text/5 hover:text-text"
        :aria-label="collapsed ? t('Expand navigation') : t('Collapse navigation')"
        :aria-expanded="!collapsed"
        @click="ui.sidebarCollapsed = !ui.sidebarCollapsed"
      >
        <Icon :name="collapsed ? 'right' : 'left'" />
        <span v-if="!collapsed">{{ t('Collapse') }}</span>
      </button>
    </nav>

    <div class="flex min-w-0 flex-1 flex-col">
      <!-- Top bar -->
      <header class="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
        <div class="flex items-center gap-3 px-4 py-2.5 md:px-6">
          <button
            class="rounded-sm p-2 text-muted md:hidden"
            :aria-label="t('Open navigation')"
            @click="mobileNav = true"
          >
            <Icon name="menu" />
          </button>
          <template v-if="topbar">
            <span class="hidden font-heading text-lg md:inline">{{ ui.clinicName }}</span>
            <nav :aria-label="t('Main')" class="hidden gap-1 lg:flex">
              <RouterLink
                v-for="item in items"
                :key="item.key"
                :to="item.path"
                class="rounded-sm px-3 py-2 text-sm font-medium"
                :class="isActive(item.path) ? 'bg-primary/10 text-primary' : 'text-muted hover:text-text'"
                :aria-current="isActive(item.path) ? 'page' : undefined"
                >{{ t(item.label) }}</RouterLink
              >
            </nav>
          </template>
          <div ref="searchEl" class="min-w-0 max-w-xl flex-1">
            <PatientPicker :placeholder="t('Search patients (press /)')" @select="openPatient" />
          </div>
          <label v-if="session.boot?.branches.length" class="hidden items-center gap-2 text-sm sm:flex">
            <span class="ch-sr">{{ t('Branch') }}</span>
            <select class="ch-input h-10 w-44" :value="session.branch" @change="changeBranch">
              <option value="">{{ t('All branches') }}</option>
              <option v-for="b in session.boot.branches" :key="b" :value="b">{{ b }}</option>
            </select>
          </label>
          <button
            v-if="ui.config.settings?.allow_user_dark_mode"
            class="rounded-sm p-2 text-muted hover:text-text"
            :aria-label="ui.mode === 'dark' ? t('Switch to light mode') : t('Switch to dark mode')"
            @click="toggleMode"
          >
            <Icon :name="ui.mode === 'dark' ? 'sun' : 'moon'" />
          </button>
          <div class="relative">
            <button
              class="grid h-10 w-10 place-items-center rounded-full bg-secondary text-sm font-medium text-on-secondary"
              :aria-label="t('User menu')"
              :aria-expanded="menuOpen"
              aria-haspopup="menu"
              @click="menuOpen = !menuOpen"
            >
              {{ initials }}
            </button>
            <div
              v-if="menuOpen"
              role="menu"
              class="absolute right-0 mt-2 w-60 rounded border border-border bg-surface p-1 shadow-pop"
              @keydown.escape="menuOpen = false"
            >
              <p class="px-3 py-2 text-sm">
                <span class="block font-medium">{{ session.boot?.full_name }}</span><span class="text-muted">{{
                  session.boot?.user
                }}</span>
              </p>
              <template v-if="ui.config.settings?.allow_user_density">
                <p class="px-3 pt-2 text-xs uppercase tracking-wide text-muted">{{ t('Density') }}</p>
                <button
                  v-for="d in ['Compact', 'Comfortable', 'Spacious']"
                  :key="d"
                  role="menuitem"
                  class="block w-full rounded-sm px-3 py-2 text-left text-sm hover:bg-text/5"
                  @click="ui.setPreference(undefined, d)"
                >
                  {{ t(d)
                  }}<span v-if="ui.config.shape.density === d.toLowerCase()" class="float-right text-primary">✓</span>
                </button>
              </template>
              <a role="menuitem" href="/app" class="block rounded-sm px-3 py-2 text-sm hover:bg-text/5">{{
                t('Open Desk')
              }}</a>
              <a
                role="menuitem"
                href="/?cmd=web_logout"
                class="flex items-center gap-2 rounded-sm px-3 py-2 text-sm text-danger hover:bg-danger/10"
                ><Icon name="logout" :size="16" />{{ t('Log out') }}</a
              >
            </div>
          </div>
        </div>
        <div
          v-if="ui.config.settings?.maintenance_banner"
          role="status"
          class="bg-warning/15 px-6 py-1.5 text-center text-sm text-text"
        >
          {{ ui.config.settings.maintenance_banner }}
        </div>
      </header>

      <main id="main" tabindex="-1" class="flex-1 px-4 py-5 md:px-6 md:py-6">
        <slot />
      </main>
    </div>

    <!-- Mobile navigation drawer -->
    <div v-if="mobileNav" class="fixed inset-0 z-50 md:hidden">
      <div class="absolute inset-0 bg-text/40" aria-hidden="true" @click="mobileNav = false" />
      <nav :aria-label="t('Main')" class="absolute inset-y-0 left-0 w-72 overflow-y-auto bg-surface p-3 shadow-pop">
        <div class="mb-3 flex items-center justify-between px-2">
          <span class="font-heading text-lg">{{ ui.clinicName }}</span>
          <button class="p-2 text-muted" :aria-label="t('Close')" @click="mobileNav = false"><Icon name="x" /></button>
        </div>
        <RouterLink
          v-for="item in items"
          :key="item.key"
          :to="item.path"
          class="flex items-center gap-3 rounded-sm px-3 font-medium"
          :class="isActive(item.path) ? 'bg-primary/10 text-primary' : 'text-text'"
          :style="{ minHeight: 'var(--touch)' }"
          @click="mobileNav = false"
          ><Icon :name="item.icon" />{{ t(item.label) }}</RouterLink
        >
      </nav>
    </div>
  </div>
</template>
