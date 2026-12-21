<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { BarChart2, Check, ChevronDown, Columns, Copy, Hourglass, Scale, Search, Table2, X } from 'lucide-vue-next';
import LeaderboardBars from './LeaderboardBars.vue';
import LeaderboardTable from './LeaderboardTable.vue';
import ModelCompareModal from './ModelCompareModal.vue';
import { boardHref, boardIdFromPath, boardPageMetadata } from '../boardPages';
import { BOARDS, COMPOSITE, findBoard, fmtCount, isPending, rowsOf, modelProvider, type BoardRow } from '../data/opensgm';

const props = defineProps<{ initialBoardId: string }>();
const activeId = ref(props.initialBoardId);
const activeBoard = computed(() => findBoard(activeId.value) ?? BOARDS[0]);
const totalRows = computed(() => rowsOf(activeBoard.value));
const copiedBoard = ref(false);

function setBoard(id: string) {
  activeId.value = id;
  copiedBoard.value = false;
  const { title, description } = boardPageMetadata(id);
  document.title = title;
  document.querySelector('meta[name="description"]')?.setAttribute('content', description);
}

function openBoard(event: MouseEvent, id: string) {
  if (event.button !== 0 || event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (id === activeId.value) return;
  event.preventDefault();
  history.pushState(null, '', (event.currentTarget as HTMLAnchorElement).href);
  setBoard(id);
}

const restoreBoard = () => setBoard(boardIdFromPath(location.pathname));
const tabs = ref<HTMLElement>();

onMounted(() => {
  setBoard(activeId.value);
  const currentTab = tabs.value?.querySelector<HTMLElement>('[aria-current="page"]');
  if (tabs.value && currentTab) {
    tabs.value.scrollLeft = Math.max(0, currentTab.offsetLeft + currentTab.offsetWidth - tabs.value.clientWidth + 4);
  }
  window.addEventListener('popstate', restoreBoard);
});
onUnmounted(() => window.removeEventListener('popstate', restoreBoard));

const searchQuery = ref('');
const archFilter = ref('all');
const viewMode = ref('split');
const views = [
  { value: 'split', label: 'Split', icon: Columns, title: 'Chart and table' },
  { value: 'chart', label: 'Chart', icon: BarChart2, title: 'Chart only' },
  { value: 'table', label: 'Table', icon: Table2, title: 'Table only' },
];

const selectedModels = ref<BoardRow[]>([]);
const isCompareOpen = ref(false);
const selectedIds = computed(() => selectedModels.value.map((m) => m.id));

function removeModelFromCompare(id: string) {
  selectedModels.value = selectedModels.value.filter((m) => m.id !== id);
  if (!selectedModels.value.length) isCompareOpen.value = false;
}

function toggleSelectModel(row: BoardRow) {
  if (selectedIds.value.includes(row.id)) removeModelFromCompare(row.id);
  else selectedModels.value.push(row);
}

async function copyBoardJson() {
  const board = activeBoard.value;
  try {
    await navigator.clipboard.writeText(JSON.stringify(board, null, 2));
    if (activeId.value !== board.id) return;
    copiedBoard.value = true;
    window.setTimeout(() => {
      if (activeId.value === board.id) copiedBoard.value = false;
    }, 1600);
  } catch {
    copiedBoard.value = false;
  }
}

const rankedRows = computed(() => totalRows.value.slice().sort((a, b) => b.value - a.value));
const ranks = computed(() => new Map(rankedRows.value.map(({ id }, i) => [id, i + 1])));
const processedRows = computed(() => {
  const q = searchQuery.value.toLowerCase().trim();
  return rankedRows.value.filter((row) => {
    if (archFilter.value === 'writable' && !row.writesWeights) return false;
    if (archFilter.value === 'static' && row.writesWeights) return false;
    if (archFilter.value === 'covered' && row.coverage !== 1) return false;
    return !q || [row.label, row.id, row.provider, row.mechanism].some((name) => name.toLowerCase().includes(q));
  });
});

const tabLabels: Record<string, string> = {
  edit: 'Edit',
  edit_transfer: 'Transfer',
  grow: 'Growth',
  skill: 'Skill',
  integrity: 'Integrity',
  honesty: 'Honesty',
  edit_long: 'Long stream',
};
</script>

<template>
  <section id="leaderboard" class="band-section min-w-0" tabindex="-1" aria-labelledby="leaderboard-title">
    <h2 id="leaderboard-title" class="border-t border-border pt-3 font-display text-[28px] leading-tight sm:pt-4 sm:text-[34px]">Leaderboard</h2>

    <nav ref="tabs" class="board-tabs mt-3" aria-label="Leaderboard boards">
      <a
        v-for="board in BOARDS"
        :key="board.id"
        :href="boardHref(board.id)"
        :aria-current="activeId === board.id ? 'page' : undefined"
        :data-board-tab="board.id"
        :data-pending="String(isPending(board))"
        :title="board.label"
        class="board-tab"
        @click="openBoard($event, board.id)"
      >
        {{ tabLabels[board.id] ?? board.label }}
        <Hourglass v-if="isPending(board)" class="size-3" aria-label="Pending" />
      </a>
    </nav>

    <div class="mt-3" :data-active-board="activeBoard.id">
      <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <h3 class="text-[17px] font-semibold">{{ activeBoard.label }}</h3>
        <span v-if="activeBoard.n != null && !isPending(activeBoard)" class="text-[12px] text-muted-foreground tabular-nums">n = {{ fmtCount(activeBoard.n) }}</span>
      </div>

      <div v-if="isPending(activeBoard)" data-pending-board class="mt-4 rounded-lg border border-border py-12 text-center">
        <Hourglass class="mx-auto mb-3 size-5 text-brand" />
        <div class="font-display text-2xl">Not measured yet</div>
        <p v-if="activeBoard.n != null" class="mt-2 text-sm text-muted-foreground">Planned n = {{ fmtCount(activeBoard.n) }}</p>
        <p v-if="activeBoard.note" class="mt-2 text-sm text-muted-foreground">{{ activeBoard.note }}</p>
      </div>

      <template v-else>
        <div class="toolbar mt-2 mb-3.5">
          <div class="toolbar-filters">
            <div class="search-field">
              <Search class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <input v-model="searchQuery" type="text" aria-label="Search models or providers" placeholder="Search models" />
              <button v-if="searchQuery" type="button" class="absolute inset-y-0 right-0 flex w-8 items-center justify-center text-muted-foreground hover:text-foreground" title="Clear search" aria-label="Clear search" @click="searchQuery = ''"><X class="size-3.5" /></button>
            </div>
            <div class="relative min-w-0">
              <select v-model="archFilter" aria-label="Filter models" class="h-9 w-full appearance-none rounded-md border border-border bg-background py-0 pr-7 pl-2.5 text-[13px]">
                <option value="all">All models</option>
                <option value="writable">Weight-writing</option>
                <option value="static">No weight write</option>
                <option value="covered">100% coverage</option>
              </select>
              <ChevronDown class="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
            </div>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <div class="flex gap-0.5 rounded-md border border-border bg-muted p-0.5" role="group" aria-label="Leaderboard view">
              <button v-for="view in views" :key="view.value" type="button" class="view-button" :aria-pressed="viewMode === view.value" :title="view.title" @click="viewMode = view.value">
                <component :is="view.icon" class="size-3.5 shrink-0" />
                {{ view.label }}
              </button>
            </div>
            <button type="button" class="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-md border border-border px-2.5 text-[13px] text-muted-foreground hover:bg-muted hover:text-foreground" :title="`Copy raw JSON for ${activeBoard.label}`" @click="copyBoardJson">
              <Check v-if="copiedBoard" class="size-3.5" /><Copy v-else class="size-3.5" />
              {{ copiedBoard ? 'Copied' : 'JSON' }}
            </button>
          </div>
        </div>

        <template v-if="processedRows.length">
          <LeaderboardBars v-if="viewMode !== 'table'" :rows="processedRows" />
          <div v-if="viewMode !== 'chart'" :class="{ 'mt-7': viewMode === 'split' }">
            <h4 class="mb-2.5 font-display text-[24px] leading-tight">Model results</h4>
            <LeaderboardTable :key="activeBoard.id" :rows="processedRows" :ranks="ranks" :selected-model-ids="selectedIds" @toggle-select-model="toggleSelectModel" />
          </div>
        </template>
        <div v-else class="rounded-lg border border-border py-12 text-center">
          <Search class="mx-auto mb-2 size-5 text-muted-foreground" />
          <p class="text-sm font-semibold">No matching models</p>
          <button type="button" class="mt-2 text-sm text-brand underline" @click="searchQuery = ''; archFilter = 'all'">Reset filters</button>
        </div>

        <div class="mt-3 flex flex-wrap justify-between gap-x-4 gap-y-1 text-[12px] leading-relaxed text-muted-foreground">
          <span>Score is accuracy over covered episodes; rejected edits stay in the denominator. Intervals use 95% bootstrap.</span>
          <span aria-live="polite" class="tabular-nums">Showing {{ processedRows.length }} of {{ totalRows.length }} models</span>
        </div>
        <div class="mt-3 max-w-4xl space-y-1 text-[13px] leading-relaxed text-muted-foreground">
          <p v-if="activeBoard.note">{{ activeBoard.note }}</p>
          <p v-if="activeBoard.id === 'overall'">{{ COMPOSITE.method }}</p>
        </div>
      </template>

      <div v-if="selectedModels.length" class="compare-tray">
        <span class="inline-flex items-center gap-1.5 text-[13px] font-semibold"><Scale class="size-4 shrink-0" />{{ selectedModels.length }} selected</span>
        <button type="button" class="h-8 rounded-md bg-foreground px-3 text-[13px] font-semibold text-background hover:opacity-85" @click="isCompareOpen = true">Compare</button>
        <button type="button" class="inline-flex size-8 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground" title="Clear selection" aria-label="Clear selection" @click="selectedModels = []"><X class="size-4" /></button>
      </div>
      <ModelCompareModal :is-open="isCompareOpen" :models="selectedModels" @close="isCompareOpen = false" @remove-model="removeModelFromCompare" />
    </div>
  </section>
</template>

<style scoped>
.board-tabs {
  position: relative;
  display: flex;
  gap: 2px;
  width: fit-content;
  max-width: 100%;
  overflow-x: auto;
  border-radius: 24px;
  background: var(--muted);
  padding: 4px;
}

.board-tab {
  display: flex;
  min-height: 35px;
  flex: none;
  align-items: center;
  gap: 5px;
  border-radius: 20px;
  padding-inline: 13px;
  color: var(--muted-foreground);
  white-space: nowrap;
  font-size: 13px;
}

.board-tab:hover { background: var(--background); color: var(--foreground); }
.board-tab[aria-current] { background: var(--foreground); color: var(--background); }
.board-tab:focus-visible { outline-offset: -2px; }

.toolbar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 9px; }
.toolbar-filters { display: grid; grid-template-columns: minmax(0, 16rem) max-content; width: min(100%, 27rem); gap: 8px; }
.search-field { position: relative; min-width: 0; }
.search-field input { width: 100%; min-width: 0; height: 36px; border: 1px solid var(--border); border-radius: 6px; padding-inline: 32px; font-size: 13px; }
.view-button { display: inline-flex; height: 28px; align-items: center; gap: 5px; border: 1px solid transparent; border-radius: 4px; padding-inline: 8px; color: var(--muted-foreground); font-size: 12px; }
.view-button:hover, .view-button[aria-pressed='true'] { color: var(--foreground); }
.view-button[aria-pressed='true'] { background: var(--background); border-color: var(--border); }

.compare-tray {
  position: fixed;
  bottom: max(16px, env(safe-area-inset-bottom));
  left: 50%;
  z-index: 40;
  display: flex;
  width: max-content;
  max-width: calc(100% - 24px);
  align-items: center;
  gap: 10px;
  transform: translateX(-50%);
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--card);
  padding: 5px 6px 5px 12px;
  box-shadow: 0 8px 28px #0002;
}
</style>
