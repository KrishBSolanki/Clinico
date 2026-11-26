<script setup lang="ts">
import { Empty } from '@/components/Bits'
import { t } from '@/i18n'
</script>

<template>
  <Empty
    icon="alert"
    :title="t('Page not found')"
    :text="t('The page you opened does not exist or you do not have access to it.')"
  >
    <RouterLink to="/?landing=no" class="mt-2 text-primary underline">{{ t('Back to dashboard') }}</RouterLink>
  </Empty>
</template>
