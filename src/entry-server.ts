import { createSSRApp } from 'vue';
import { renderToString, ssrInterpolate, ssrRenderAttr } from 'vue/server-renderer';
import App from './App.vue';
import { boardPageFile, boardPageMetadata } from './boardPages';
import { BOARDS } from './data/opensgm';

export const pages = BOARDS.map(({ id }) => ({ id, file: boardPageFile(id) }));

export async function renderPage(boardId: string) {
  const { title, description } = boardPageMetadata(boardId);
  const app = createSSRApp(App, { initialBoardId: boardId });
  return {
    title: `<title>${ssrInterpolate(title)}</title>`,
    description: `<meta name="description"${ssrRenderAttr('content', description)} />`,
    app: `<div id="app"${ssrRenderAttr('data-ssg-board', boardId)}>${await renderToString(app)}</div>`,
  };
}
