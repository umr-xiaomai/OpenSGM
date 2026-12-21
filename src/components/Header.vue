<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue';
import { Github, Menu, Moon, Sun, X } from 'lucide-vue-next';
import { BENCHMARK } from '../data/opensgm';
import { useTheme } from '../composables/useTheme';
import SiteLogo from './SiteLogo.vue';
import { UPSTREAM_REPO_URL } from './links';

const NAV_ITEMS = [
  { id: 'leaderboard', label: 'Leaderboard' },
  { id: 'protocol', label: 'Protocol' },
  { id: 'datasets', label: 'Datasets' },
  { id: 'repro', label: 'Reproduce' },
];

const { theme, toggleTheme } = useTheme();
const activeSection = ref('leaderboard');
const mobileOpen = ref(false);
const header = ref<HTMLElement>();
const menuButton = ref<HTMLButtonElement>();

function updateActiveSection() {
  const top = (header.value?.getBoundingClientRect().bottom ?? 76) + 24;
  const { scrollTop, scrollHeight, clientHeight } = document.documentElement;

  if (scrollHeight - clientHeight - scrollTop <= 1) {
    // Near the footer, multiple anchors can share the same final scroll position.
    const target = NAV_ITEMS.find(({ id }) => window.location.hash === `#${id}`);
    const targetTop = target && document.getElementById(target.id)?.getBoundingClientRect().top;
    if (target && targetTop != null && targetTop > top && targetTop < clientHeight) {
      activeSection.value = target.id;
      return;
    }
    if (scrollTop > 0) {
      activeSection.value = NAV_ITEMS[NAV_ITEMS.length - 1].id;
      return;
    }
  }

  activeSection.value = NAV_ITEMS.findLast(({ id }) => {
    const section = document.getElementById(id);
    return section && section.getBoundingClientRect().top <= top;
  })?.id ?? 'leaderboard';
}

function closeMenu(event: KeyboardEvent) {
  if (event.key === 'Escape' && mobileOpen.value) {
    mobileOpen.value = false;
    menuButton.value?.focus();
  }
}

function dismissMenu(event: PointerEvent) {
  if (event.target instanceof Node && !header.value?.contains(event.target)) mobileOpen.value = false;
}

onMounted(() => {
  updateActiveSection();
  window.addEventListener('scroll', updateActiveSection, { passive: true });
  window.addEventListener('hashchange', updateActiveSection);
  window.addEventListener('resize', updateActiveSection);
  document.addEventListener('keydown', closeMenu);
  document.addEventListener('pointerdown', dismissMenu);
});

onBeforeUnmount(() => {
  window.removeEventListener('scroll', updateActiveSection);
  window.removeEventListener('hashchange', updateActiveSection);
  window.removeEventListener('resize', updateActiveSection);
  document.removeEventListener('keydown', closeMenu);
  document.removeEventListener('pointerdown', dismissMenu);
});
</script>

<template>
  <header ref="header" class="sticky top-0 z-40 border-b border-border bg-background">
    <div class="site-container flex h-[68px] items-center justify-between gap-3 md:grid md:h-[76px] md:grid-cols-[1fr_auto_1fr]">
      <a href="#top" class="inline-flex h-9 w-fit items-center gap-1.5 rounded-full bg-muted py-0.5 pr-3 pl-1.5 text-foreground hover:bg-accent" aria-label="OpenSGM home" @click="mobileOpen = false">
        <SiteLogo class="size-7 shrink-0" />
        <span class="font-display text-[17px] font-bold leading-none">{{ BENCHMARK.name }}</span>
      </a>

      <nav class="hidden items-center gap-0.5 rounded-full bg-muted p-1 md:flex" aria-label="Page navigation">
        <a
          v-for="item in NAV_ITEMS"
          :key="item.id"
          :href="`#${item.id}`"
          :data-nav-id="item.id"
          :aria-current="activeSection === item.id ? 'location' : undefined"
          class="flex h-8 items-center rounded-full px-3.5 text-[13px] text-muted-foreground hover:bg-background hover:text-foreground aria-[current=location]:bg-foreground aria-[current=location]:text-background"
        >{{ item.label }}</a>
      </nav>

      <div class="flex items-center gap-1.5 justify-self-end">
        <a :href="UPSTREAM_REPO_URL" target="_blank" rel="noopener noreferrer" class="icon-button" title="GitHub repository" aria-label="GitHub repository">
          <Github class="size-4" />
        </a>
        <button type="button" class="icon-button" :title="theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'" :aria-label="theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'" @click="toggleTheme">
          <Sun v-if="theme === 'dark'" class="size-4" />
          <Moon v-else class="size-4" />
        </button>
        <button ref="menuButton" type="button" class="icon-button md:hidden!" aria-label="Navigation menu" aria-controls="mobile-navigation" :aria-expanded="mobileOpen" @click="mobileOpen = !mobileOpen">
          <X v-if="mobileOpen" class="size-4" />
          <Menu v-else class="size-4" />
        </button>
      </div>
    </div>

    <nav v-show="mobileOpen" id="mobile-navigation" class="site-container grid gap-1 border-t border-border py-2 md:hidden!" aria-label="Mobile page navigation">
      <a
        v-for="item in NAV_ITEMS"
        :key="item.id"
        :href="`#${item.id}`"
        :aria-current="activeSection === item.id ? 'location' : undefined"
        class="rounded-md px-3 py-2.5 text-sm hover:bg-muted aria-[current=location]:bg-muted aria-[current=location]:font-semibold"
        @click="mobileOpen = false"
      >{{ item.label }}</a>
    </nav>
  </header>
</template>
