import { createApp, createSSRApp } from 'vue';
import './index.css';
import App from './App.vue';
import { boardIdFromPath } from './boardPages';

const root = document.querySelector<HTMLElement>('#app')!;
const prerenderedBoard = root.dataset.ssgBoard;
const create = prerenderedBoard ? createSSRApp : createApp;
create(App, { initialBoardId: prerenderedBoard ?? boardIdFromPath(location.pathname) }).mount(root);
