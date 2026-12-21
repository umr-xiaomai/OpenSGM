import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { basename, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'vite';

const root = fileURLToPath(new URL('../../', import.meta.url));
const outDir = join(root, 'dist');
// Place the temporary bundle where Node can resolve the project's dependencies.
const ssrDir = await mkdtemp(join(root, 'node_modules', '.opensgm-ssg-'));

try {
  await build({ root, build: { outDir } });
  await build({
    root,
    build: {
      ssr: 'src/entry-server.ts',
      outDir: ssrDir,
      copyPublicDir: false,
      rollupOptions: { output: { entryFileNames: 'render.mjs' } },
    },
  });

  const { pages, renderPage } = await import(pathToFileURL(join(ssrDir, 'render.mjs')));
  const markers = {
    title: '<title>OpenSGM</title>',
    description: '<meta name="description" content="" />',
    app: '<div id="app"><!--ssg:app--></div>',
  };
  const template = await readFile(join(outDir, 'index.html'), 'utf8');
  for (const marker of Object.values(markers)) {
    if (!template.includes(marker)) throw new Error(`Missing HTML template marker: ${marker}`);
  }

  const files = new Set();
  for (const { id, file } of pages) {
    if (basename(file) !== file || files.has(file)) throw new Error(`Invalid SSG page: ${file}`);
    const rendered = await renderPage(id);
    let html = template;
    for (const [name, marker] of Object.entries(markers)) {
      html = html.replace(marker, () => rendered[name]);
    }
    await writeFile(join(outDir, file), html);
    files.add(file);
  }
  console.log(`Prerendered ${files.size} HTML pages in dist/`);
} finally {
  await rm(ssrDir, { recursive: true, force: true });
}
