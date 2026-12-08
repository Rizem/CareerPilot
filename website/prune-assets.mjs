import { readdir, readFile, unlink, access } from 'node:fs/promises';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

// Только хешированные копии CSS/JS; исходники, изображения и прочие ресурсы не затрагиваются.
const base = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const docs = join(base, 'docs');
const assets = join(docs, 'assets');
const pattern = /^(?:site|orbit|atlas)-[a-f0-9]{12}\.(?:css|js)$/;
const required = ['index.html', 'en/index.html', 'creator/index.html', 'en/creator/index.html'];
for (const page of required) await access(join(docs, page));

async function pages(dir) {
  const files = [];
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const p = join(dir, entry.name);
    if (entry.isDirectory()) files.push(...await pages(p));
    else if (entry.isFile() && p.endsWith('.html')) files.push(p);
  }
  return files;
}
const referenced = new Set();
for (const p of await pages(docs)) {
  const html = await readFile(p, 'utf8');
  for (const m of html.matchAll(/(?:site|orbit|atlas)-[a-f0-9]{12}\.(?:css|js)/g)) referenced.add(m[0]);
}
assert.ok(referenced.size > 0, 'В HTML не найдено ни одного версионированного ресурса: очистка остановлена.');
for (const name of referenced) await access(join(assets, name));

const obsolete = [];
for (const entry of await readdir(assets, { withFileTypes: true })) {
  if (entry.isFile() && pattern.test(entry.name) && !referenced.has(entry.name)) obsolete.push(entry.name);
}
const apply = process.argv.includes('--apply');
for (const name of obsolete.sort()) {
  console.log(`${apply ? 'Удаление' : 'К удалению'}: ${name}`);
  if (apply) await unlink(join(assets, name));
}
console.log(`Сохранено ${referenced.size} используемых версий; ${apply ? 'удалено' : 'найдено'} ${obsolete.length} устаревших копий.`);
if (!apply) console.log('Для фактической очистки после проверки сайта добавьте --apply.');
