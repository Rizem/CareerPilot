import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { renderAtlas } from './atlas.mjs';
import { ru, en, links } from './content.mjs';
import { proofRail } from './orbit.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const source = join(root, 'docs', 'assets');
const output = join(root, 'website', 'dist');
const assets = join(output, 'assets');
const site = 'https://rizem.github.io/Vocanaut/';
await mkdir(assets, { recursive: true });

const staticAssets = [
  'desktop.png', 'desktop.webp', 'desktop-780.webp', 'analytics.png',
  'favicon.ico', 'icon-32.png', 'icon-128.png', 'icon-180.png', 'icon-512.png',
  'social-preview.png', 'social-preview-ru.png',
];
await Promise.all(staticAssets.map(name => copyFile(join(source, name), join(assets, name))));

const assetVersions = {};
for (const name of ['site.css', 'orbit.css', 'atlas.css', 'atlas.js']) {
  const bytes = await readFile(join(source, name));
  const hash = createHash('sha256').update(bytes).digest('hex').slice(0, 12);
  const versioned = name.replace(/\.(css|js)$/, `-${hash}.$1`);
  await writeFile(join(assets, versioned), bytes);
  assetVersions[name] = versioned;
}
const assetPath = (base, name) => base + 'assets/' + (assetVersions[name] ?? name);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const arrow='<svg aria-hidden="true" width="15" height="15" viewBox="0 0 20 20" fill="none"><path d="M5 15 15 5M6 5h9v9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const link=(url,label,cls='text-link',icon=arrow)=>`<a class="${cls}" href="${esc(url)}">${esc(label)} ${icon}</a>`;
const index=(s)=>`<span class="section-index">${esc(s)}</span>`;
const num=i=>String(i+1).padStart(2,'0');

function renderCreator(c){
 const en=c.lang==='en',base=en?'../../':'../',home='../',asset=n=>assetPath(base,n), title=en?'About the creator':'О создателе Vocanaut',canonical=site+(en?'en/':'')+'creator/';
 return `<!doctype html><html lang="${c.lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#080B10"><title>${title} — Vocanaut</title><meta name="description" content="${esc(c.creator.body)}"><link rel="canonical" href="${canonical}"><link rel="alternate" hreflang="ru" href="${site}creator/"><link rel="alternate" hreflang="en" href="${site}en/creator/"><link rel="icon" href="${asset('favicon.ico')}"><link rel="stylesheet" href="${asset('site.css')}"><link rel="stylesheet" href="${asset('orbit.css')}"></head><body class="creator-page orbit-creator"><a class="skip-link" href="#main">${esc(c.skip)}</a><header class="site-header"><div class="nav-shell wrap"><a class="wordmark" href="${home}"><img src="${asset('icon-128.png')}" width="38" height="38" alt="">Vocanaut</a><div class="nav-actions"><div class="language-switch" aria-label="${en?'Language':'Язык'}"><a href="${en?'../../creator/':'./'}" lang="ru" hreflang="ru" ${en?'':'aria-current="page"'}>RU</a><a href="${en?'./':'../en/creator/'}" lang="en" hreflang="en" ${en?'aria-current="page"':''}>EN</a></div>${link(home,en?'Product':'К продукту','nav-download','')}</div></div></header><main id="main"><section class="section wrap creator-section"><div class="creator-layout"><div class="creator-mark" aria-hidden="true"><div class="creator-ring"></div><img src="${asset('icon-512.png')}" alt="" width="180" height="180"></div><div>${index(title.toUpperCase())}<h1>${esc(c.creator.name)}</h1><div class="creator-role">${esc(c.creator.role)}</div><p class="section-copy">${esc(c.creator.body)}</p><p class="contribution">${esc(c.creator.contribution)}</p><div class="skills-line">${c.creator.skills.map(esc).join('<i aria-hidden="true"></i>')}</div><div class="creator-actions">${link(links.creator,c.authorLink,'button secondary')}${link(links.case,c.case.cta,'button secondary')}</div></div></div></section><section class="section wrap creator-work"><h2>${en?'From idea to system':'От идеи к системе'}</h2><div class="case-steps">${proofRail(links,en)}${c.case.phases.map((p,i)=>`<article><span>${num(i)}</span><div><h3>${esc(p.title)}</h3><p>${esc(p.text)}</p></div></article>`).join('')}</div></section></main><footer class="footer"><div class="wrap footer-inner"><a class="wordmark footer-mark" href="${home}"><img src="${asset('icon-32.png')}" width="25" height="25" alt="">Vocanaut</a><p>${link(home,en?'Return to the product':'Вернуться к продукту','footer-author','')}</p></div></footer></body></html>\n`;
}

for (const [locale, prefix] of [[ru, ''], [en, 'en']]) {
  const section = join(output, prefix);
  const author = join(section, 'creator');
  await mkdir(author, { recursive: true });
  await writeFile(join(section, 'index.html'), renderAtlas(locale, assetPath, site), 'utf8');
  await writeFile(join(author, 'index.html'), renderCreator(locale), 'utf8');
}
await writeFile(join(output,'sitemap.xml'),`<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">${[['','en/'],['creator/','en/creator/']].flatMap(pair=>pair.map(url=>`<url><loc>${site+url}</loc><xhtml:link rel="alternate" hreflang="ru" href="${site+pair[0]}"/><xhtml:link rel="alternate" hreflang="en" href="${site+pair[1]}"/><xhtml:link rel="alternate" hreflang="x-default" href="${site+pair[0]}"/></url>`)).join('')}</urlset>\n`,'utf8');
await writeFile(join(output, 'robots.txt'), `User-agent: *\nAllow: /\nSitemap: ${site}sitemap.xml\n`, 'utf8');
await writeFile(join(output, '.nojekyll'), '');
console.log('Собран сайт Vocanaut в website/dist.');
