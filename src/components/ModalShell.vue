<script setup lang="ts">
import { ref, watch } from 'vue';
import { X } from 'lucide-vue-next';

const props = defineProps<{ open: boolean; title: string; wide?: boolean }>();
const emit = defineEmits<{ close: [] }>();
const dialog = ref<HTMLDialogElement>();

watch(() => props.open, (open) => {
  if (!dialog.value) return;
  if (open && !dialog.value.open) dialog.value.showModal();
  if (!open && dialog.value.open) dialog.value.close();
}, { flush: 'post' });
</script>

<template>
  <dialog
    ref="dialog"
    :aria-label="title"
    :class="{ 'modal-wide': wide }"
    @cancel.prevent="emit('close')"
    @click.self="emit('close')"
  >
    <div v-if="open" class="modal-frame">
      <div class="flex shrink-0 items-start justify-between gap-3 border-b border-border px-4 py-3.5 sm:px-5">
        <div class="min-w-0">
          <h2 class="font-display text-[24px] leading-tight sm:text-[28px]">{{ title }}</h2>
          <div v-if="$slots.subtitle" class="mt-1 text-[13px] leading-snug text-muted-foreground"><slot name="subtitle" /></div>
        </div>
        <button type="button" class="icon-button" aria-label="Close dialog" title="Close dialog" autofocus @click="emit('close')"><X class="size-4" /></button>
      </div>
      <slot />
    </div>
  </dialog>
</template>

<style scoped>
dialog {
  margin: auto;
  width: min(calc(100% - 24px), 48rem);
  max-height: calc(100dvh - 24px);
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--card);
  color: var(--foreground);
  box-shadow: 0 16px 60px #0003;
}

dialog.modal-wide { width: min(calc(100% - 24px), 62rem); }
dialog::backdrop { background: #0008; }
.modal-frame { display: flex; flex-direction: column; max-height: calc(100dvh - 26px); }
</style>
