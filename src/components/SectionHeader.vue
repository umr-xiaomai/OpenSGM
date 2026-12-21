<script setup lang="ts">
defineProps<{
  index: string;
  title: string;
  description?: string;
}>();
</script>

<template>
  <div class="mb-4 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 border-t border-border pt-5">
    <h2 class="flex items-baseline gap-2.5 font-display text-[28px] leading-tight sm:text-[34px]">
      {{ title }}
      <span class="font-sans text-[12px] font-normal text-muted-foreground" aria-hidden="true">{{ index }}</span>
    </h2>
    <p v-if="description" class="text-[13px] text-muted-foreground">{{ description }}</p>
  </div>
</template>
