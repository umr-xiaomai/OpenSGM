/**
 * OpenSGM data layer.
 *
 * The only data source is `./opensgm.generated.json`, produced by
 * `scripts/sgm/build_site_data.py` from report artifacts. This file narrows
 * types, sorts and formats values; it contains no hardcoded leaderboard numbers.
 */

import raw from './opensgm.generated.json';

export interface SgmBenchmark {
  name: string;
  short: string;
  version: string;
  framework: string;
  updated: string;
}

export interface BoardRow {
  id: string;
  label: string;
  provider: string;
  /** Short architecture label, e.g. "Paged · online write". */
  mechanism: string;
  /** Test-time compute tier the run was scored under (T1 / T2 / T3). */
  tier: string;
  /** Whether the model writes weights at test time (online write / adapters). */
  writesWeights: boolean;
  /** Metric value in 0–1 (accuracy over covered episodes). */
  value: number;
  /** 95% bootstrap CI in 0–1; null when not computed. */
  ci: [number, number] | null;
  /** Share of episodes with a scorable answer in 0–1; null when not reported. */
  coverage: number | null;
}

export interface Board {
  id: string;
  label: string;
  n: number | null;
  /** 'pending' = no scores yet; no numbers are rendered. */
  state?: 'pending';
  note?: string;
  rows?: BoardRow[];
}

export interface CompositeInfo {
  label: string;
  method: string;
}

export interface ProtocolRow {
  name: string;
  value: string;
}

export interface DatasetSuite {
  id: string;
  name: string;
  n: string;
  desc: string;
}

export interface ReproInfo {
  command: string;
  repo: string;
}

export interface SgmData {
  benchmark: SgmBenchmark;
  composite: CompositeInfo;
  defaultBoard: string;
  boards: Board[];
  protocol: ProtocolRow[];
  datasets: DatasetSuite[];
  repro: ReproInfo;
}

export const DATA = raw as unknown as SgmData;
export const BENCHMARK = DATA.benchmark;
export const COMPOSITE = DATA.composite;
export const BOARDS = DATA.boards;
export const PROTOCOL = DATA.protocol;
export const DATASETS = DATA.datasets;
export const REPRO = DATA.repro;

export const isPending = (board: Board): boolean => board.state === 'pending';

export const rowsOf = (board: Board): BoardRow[] => board.rows ?? [];

/** Sort by metric value, descending. */
export const sortedRows = (board: Board): BoardRow[] =>
  rowsOf(board).slice().sort((a, b) => b.value - a.value);

export const findBoard = (id: string): Board | undefined => BOARDS.find((board) => board.id === id);

/** Default tab: the payload's defaultBoard, otherwise the first board. */
export const DEFAULT_BOARD: string =
  findBoard(DATA.defaultBoard)?.id ?? BOARDS[0]?.id ?? 'overall';

export const SHIPPED_BOARDS = BOARDS.filter((board) => !isPending(board));
export const PENDING_BOARDS = BOARDS.filter(isPending);

export const MODEL_COUNT = new Set(SHIPPED_BOARDS.flatMap((board) => rowsOf(board).map((row) => row.id)))
  .size;

export const fmtCount = (n: number): string => n.toLocaleString('en-US');

/** 0–1 → percentage (two decimals by default). */
export const fmtPct = (value: number, digits = 2): string => `${(value * 100).toFixed(digits)}%`;

export const fmtCi = (ci: [number, number] | null): string =>
  ci ? `[${fmtPct(ci[0])} – ${fmtPct(ci[1])}]` : '—';

/** Coverage: integers without decimals, otherwise two decimals. */
export const fmtCoverage = (coverage: number | null): string => {
  if (coverage == null) return '—';
  const pct = coverage * 100;
  return Number.isInteger(pct) ? `${pct}%` : `${pct.toFixed(2)}%`;
};

export const isIncompleteCoverage = (row: BoardRow): boolean =>
  row.coverage != null && row.coverage < 1;

/** Model id → family color (visual mapping only; not part of the protocol). */
const MODEL_COLORS: Array<[RegExp, string]> = [
  [/^adhara/i, 'var(--color-starlife)'],
  [/^rag|^prompt/i, 'var(--color-zhipu)'],
  [/^lora/i, 'var(--color-kimi)'],
  [/^moe/i, 'var(--color-qwen)'],
  [/^dense/i, 'var(--color-deepseek)'],
];

export const modelColor = (id: string): string => {
  for (const [pattern, color] of MODEL_COLORS) {
    if (pattern.test(id)) return color;
  }
  return 'var(--muted-foreground)';
};

const ROW_INDEX = new Map<string, BoardRow>();
for (const board of SHIPPED_BOARDS) {
  for (const row of rowsOf(board)) {
    if (!ROW_INDEX.has(row.id)) ROW_INDEX.set(row.id, row);
  }
}

/** Provider / creator recorded in the report's model block. */
export const modelProvider = (id: string): string => ROW_INDEX.get(id)?.provider ?? 'Independent';

export const modelTier = (id: string): string => ROW_INDEX.get(id)?.tier ?? '—';

export interface SuiteScoreItem {
  boardId: string;
  boardLabel: string;
  value: number;
  ci: [number, number] | null;
  coverage: number | null;
  writesWeights: boolean;
}

/** Get all track evaluations for a particular model id. */
export const getModelSuiteScores = (modelId: string): SuiteScoreItem[] => {
  const result: SuiteScoreItem[] = [];
  for (const board of SHIPPED_BOARDS) {
    const row = rowsOf(board).find((r) => r.id === modelId);
    if (row) {
      result.push({
        boardId: board.id,
        boardLabel: board.id === 'overall' ? 'Overall' : board.label,
        value: row.value,
        ci: row.ci,
        coverage: row.coverage,
        writesWeights: row.writesWeights,
      });
    }
  }
  return result;
};

/** Get overall leaderboard top performer. */
export const getOverallLeader = (): BoardRow | null => {
  const overallBoard = findBoard('overall');
  if (!overallBoard) return null;
  const sorted = sortedRows(overallBoard);
  return sorted[0] ?? null;
};
