import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';

const dist = new URL('../../dist/', import.meta.url);
const payload = JSON.parse(await readFile(new URL('../../src/data/opensgm.generated.json', import.meta.url), 'utf8'));
const logoFiles = ['opensgm-logo.svg', 'opensgm-logo-dark.svg'];

const index = await readFile(new URL('index.html', dist), 'utf8');
const paths = new Map();
for (const [tag] of index.matchAll(/<a\b[^>]*data-board-tab="[^"]+"[^>]*>/g)) {
  const id = tag.match(/\bdata-board-tab="([^"]+)"/)[1];
  const href = tag.match(/\bhref="([^"]+)"/)?.[1];
  assert.ok(href?.startsWith('./') && href.endsWith('#leaderboard'), `${id} has a relative board link`);
  paths.set(id, href);
}

test('every board is linked to a different static page', () => {
  assert.equal(paths.size, payload.boards.length);
  assert.equal(new Set(paths.values()).size, paths.size);
  assert.equal(paths.get(payload.defaultBoard), './#leaderboard');
});

test('publishes both site logos unchanged', async () => {
  for (const file of logoFiles) {
    const source = await readFile(new URL(`../../public/${file}`, import.meta.url));
    assert.deepEqual(await readFile(new URL(file, dist)), source);
  }
});

test('payload exposes only published fields', () => {
  assert.deepEqual(Object.keys(payload).sort(), [
    '_generated',
    'benchmark',
    'boards',
    'bootstrapSeed',
    'composite',
    'datasets',
    'defaultBoard',
    'protocol',
    'repro',
  ].sort());
  assert.deepEqual(Object.keys(payload._generated).sort(), ['reports', 'tool']);
});

const titles = new Set();
for (const board of payload.boards) {
  test(`prerenders ${board.id}`, async () => {
    const pageUrl = new URL(paths.get(board.id), dist);
    const html = pageUrl.pathname === dist.pathname ? index : await readFile(pageUrl, 'utf8');
    assert.ok(html.includes(`data-ssg-board="${board.id}"`));
    assert.ok(html.includes(`data-active-board="${board.id}"`));

    const title = html.match(/<title>([^<]+)<\/title>/)?.[1];
    assert.ok(title && !titles.has(title), 'page has a unique title');
    titles.add(title);
    assert.match(html, /<meta name="description" content="[^"]+"/);
    const favicon = html.match(/<link rel="icon"[^>]*>/)?.[0];
    assert.ok(favicon?.includes('href="./opensgm-logo.svg"'));
    assert.ok(favicon.includes('data-light-href="./opensgm-logo.svg"'));
    assert.ok(favicon.includes('data-dark-href="./opensgm-logo-dark.svg"'));
    const logoSources = [...html.matchAll(/<img\b[^>]*\bsrc="\.\/(opensgm-logo(?:-dark)?\.svg)"/g)]
      .map((match) => match[1]);
    for (const file of logoFiles) assert.equal(logoSources.filter((src) => src === file).length, 3);

    for (const id of ['leaderboard', 'protocol', 'datasets', 'repro']) {
      assert.ok(html.includes(`<section id="${id}"`), `missing section: ${id}`);
    }

    const modelIds = [...html.matchAll(/<tr\b[^>]*\bdata-model-id="([^"]+)"/g)].map((match) => match[1]);
    const metricIds = [...html.matchAll(/<figure\b[^>]*\bdata-metric="([^"]+)"/g)].map((match) => match[1]);
    const plottedIds = [...html.matchAll(/<div\b[^>]*data-bar-row[^>]*\bdata-model-id="([^"]+)"/g)].map((match) => match[1]);
    if (board.state === 'pending') {
      assert.match(html, /Not measured yet/);
      assert.deepEqual(modelIds, []);
      assert.deepEqual(metricIds, []);
      assert.deepEqual(plottedIds, []);
    } else {
      assert.match(html, /<table\b/);
      assert.deepEqual(modelIds.sort(), (board.rows ?? []).map((row) => row.id).sort());
      assert.deepEqual(metricIds, ['accuracy', 'ci', 'coverage']);
      assert.deepEqual(plottedIds.sort(), modelIds);
    }

    const datasetIds = [...html.matchAll(/<button\b[^>]*\bdata-dataset-id="([^"]+)"/g)].map((match) => match[1]);
    assert.deepEqual(datasetIds, payload.datasets.map((dataset) => dataset.id));
    assert.match(html, /data-protocol-table/);
    assert.match(html, /data-repro-command/);

    for (const [pattern, type] of [
      [/<script\b[^>]*src="(\.\/assets\/[^"]+\.js)"/, 'JavaScript'],
      [/<link\b[^>]*href="(\.\/assets\/[^"]+\.css)"/, 'CSS'],
    ]) {
      const asset = html.match(pattern)?.[1];
      assert.ok(asset, `missing ${type} link`);
      assert.ok((await readFile(new URL(asset, dist))).length > 0, `missing asset: ${asset}`);
    }
  });
}
