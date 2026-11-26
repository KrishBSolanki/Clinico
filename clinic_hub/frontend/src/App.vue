<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from '@/layouts/AppShell.vue'
import Toaster from '@/components/Toaster.vue'

const route = useRoute()
const bare = computed(() => !!route.meta.bare)
</script>

<template>
  <RouterView v-if="bare" />
  <AppShell v-else>
    <RouterView v-slot="{ Component }">
      <Suspense>
        <component :is="Component" />
        <template #fallback>
          <div class="space-y-3" aria-busy="true"><div v-for="i in 5" :key="i" class="ch-skeleton h-12" /></div>
        </template>
      </Suspense>
    </RouterView>
  </AppShell>
  <Toaster />
</template>
