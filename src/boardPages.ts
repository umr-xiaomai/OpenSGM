import { BOARDS, DEFAULT_BOARD, SHIPPED_BOARDS, findBoard, isPending } from './data/opensgm';

export function boardPageFile(boardId: string): string {
  return boardId === DEFAULT_BOARD ? 'index.html' : `leaderboard-${boardId.replaceAll('_', '-')}.html`;
}

export function boardHref(boardId: string): string {
  return `${boardId === DEFAULT_BOARD ? './' : `./${boardPageFile(boardId)}`}#leaderboard`;
}

export function boardIdFromPath(path: string): string {
  const file = path.split('/').pop();
  return BOARDS.find((board) => boardPageFile(board.id) === file)?.id ?? DEFAULT_BOARD;
}

export function boardPageMetadata(boardId: string): { title: string; description: string } {
  const board = findBoard(boardId);
  if (!board || board.id === DEFAULT_BOARD) {
    if (SHIPPED_BOARDS.length === 0) {
      return {
        title: 'OpenSGM | Self-Growing Models Benchmark',
        description:
          'OpenSGM benchmarks self-growing language models on acquisition, retention, growth yield, skill formation, edit integrity and honesty. Scores are pending until report artifacts are published.',
      };
    }
    return {
      title: 'OpenSGM | Self-Growing Models Benchmark',
      description:
        'OpenSGM benchmarks self-growing language models on acquisition, retention, growth yield, skill formation, edit integrity and honesty. Compare scores, coverage and 95% confidence intervals.',
    };
  }
  const summary = isPending(board)
    ? `OpenSGM ${board.label} benchmark. Scores are pending.`
    : `Compare model scores, coverage and 95% confidence intervals on OpenSGM ${board.label}.`;
  return {
    title: `${board.label} Leaderboard | OpenSGM`,
    description: board.note ? `${summary} ${board.note}` : summary,
  };
}
