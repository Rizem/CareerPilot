import { readFile, access, stat } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { dirname, resolve, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const docs = execFileSync('git', ['ls-files', '-z', '--', '*.md'], {cwd: root, encoding: 'utf8'}).split('\0').filter(Boolean);
const problems = [];
let links = 0;
let diagrams = 0;
for (const file of docs) {
  const text = await readFile(resolve(root, file), 'utf8');
  if (text.includes('\uFFFD')) problems.push(`${file}: символ замены Unicode`);
  const blocks = [...text.matchAll(/^\s*```mermaid\s*\r?\n([\s\S]*?)^\s*```\s*$/gm)];
  const opens = [...text.matchAll(/^\s*```mermaid\s*$/gm)].length;
  if (opens !== blocks.length) problems.push(`${file}: незакрытый блок Mermaid`);
  for (const [, diagram] of blocks) {
    diagrams++;
    if (!/^(?:flowchart|graph|sequenceDiagram|erDiagram|stateDiagram|classDiagram)\b/.test(diagram.trim())) {
      problems.push(`${file}: неизвестный тип Mermaid`);
    }
  }
  // Исключаем блоки кода, чтобы примеры команд не считались ссылками.
  const markdown = text.replace(/^```[^\n]*\n[\s\S]*?^```\s*$/gm, '');
  const urls = [
    ...[...markdown.matchAll(/\]\(([^)\n]+)\)/g)].map(m => m[1]),
    ...[...markdown.matchAll(/<(?:a|img)\b[^>]*?\b(?:href|src)="([^"]+)"/gi)].map(m => m[1])
  ];
  for (let url of urls) {
    url = url.trim().replace(/^<|>$/g, '');
    if (/^(?:https?:|mailto:|#)/i.test(url)) continue;
    const local = url.split('#')[0].split('?')[0];
    if (!local) continue;
    links++;
    try {
      const p = resolve(root, dirname(file), decodeURIComponent(local));
      const rel = relative(root, p);
      assert.ok(!rel.startsWith('..') && !rel.startsWith('/'), 'Ссылка за пределы репозитория');
      await access(p);
      const type = await stat(p);
      assert.ok(type.isFile() || type.isDirectory());
    } catch { problems.push(`${file}: недоступная ссылка ${url}`); }
  }
}
if (problems.length) {
  console.error(problems.join('\n'));
  process.exitCode = 1;
} else {
  console.log(`Проверено ${docs.length} Markdown-файлов, ${links} локальных ссылок и ${diagrams} блоков Mermaid.`);
}
