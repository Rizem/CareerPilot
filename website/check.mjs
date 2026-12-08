import assert from 'node:assert/strict';
import { readFile, access } from 'node:fs/promises';
import { dirname, join, resolve, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const docs=resolve(dirname(fileURLToPath(import.meta.url)),'dist');
const pages=[['ru',join(docs,'index.html')],['en',join(docs,'en','index.html')]];
const required=['hero','product','mission','knowledge','analytics','workflow','architecture','decisions','privacy','case','creator','download'];
let resources=0, anchorCount=0;
let shape;
for(const [lang,file] of pages){
  const html=await readFile(file,'utf8');
  assert.match(html,new RegExp(`<html lang="${lang}">`));
  assert.equal((html.match(/<h1>/g)||[]).length,1);
  assert.doesNotMatch(html,/\uFFFD|CareerPilot|@(?:gmail|mail|yandex)\./i);
  const ids=[...html.matchAll(/\sid="([^"]+)"/g)].map(match=>match[1]);
  assert.equal(new Set(ids).size,ids.length,'Duplicate HTML ID');
  for(const id of required) assert.ok(ids.includes(id),`Missing section ${id}`);
  for(const m of html.matchAll(/\b(?:href|src)="([^"]+)"/g)){
    const url=m[1];
    if(url.startsWith('https://')){assert.ok(url.startsWith('https://github.com/Rizem')||url.startsWith('https://rizem.github.io/Vocanaut/'),`Unexpected external URL: ${url}`);continue;}
    if(url.startsWith('#')){assert.ok(ids.includes(url.slice(1)),`Broken anchor ${url}`);anchorCount++;continue;}
    assert.ok(!url.startsWith('/')&&!url.includes('file:'),`Nonportable local URL: ${url}`);
    const p=resolve(dirname(file),url.split('?')[0]);
    assert.ok(!relative(docs,p).startsWith('..'),`Resource outside website/dist: ${p}`);
    await access(p);resources++;
  }
  for(const m of html.matchAll(/\bsrcset="([^"]+)"/g)){
    for(const part of m[1].split(',')) {const path=part.trim().split(/\s+/)[0];await access(resolve(dirname(file),path));resources++;}
  }
  for(const m of html.matchAll(/<img\b[^>]*>/g))assert.match(m[0],/\balt="[^"]*"/,'Missing image alt');
  for(const m of html.matchAll(/<button\b[^>]*>/g))assert.match(m[0],/\btype="button"/,'Button type missing');
  const json=JSON.parse(html.match(/<script type="application\/json" id="site-data">([\s\S]*?)<\/script>/)[1]);
  const jsonld=JSON.parse(html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1]);
  assert.equal(json.lang,lang);assert.equal(jsonld['@graph'][0].name,'Vocanaut');
  const current=Object.fromEntries(['screens','mission','knowledge','workflow','nodes'].map(k=>[k,json[k].length]));
  if(shape) assert.deepEqual(current,shape,'Localization state counts differ');else shape=current;
  console.log(`${lang}: ${ids.length} unique IDs; metadata, section presence and static resources OK.`);
}
console.log(`Verified ${resources} local resource references, ${anchorCount} internal anchors; interactive state shape ${JSON.stringify(shape)}.`);
for(const [lang,folder] of [['ru','creator'],['en','en/creator']]){
  const file=join(docs,folder,'index.html'),html=await readFile(file,'utf8');
  assert.match(html,new RegExp(`<html lang="${lang}">`));
  assert.match(html,/<h1>[^<]+<\/h1>/);
  for(const [,url] of html.matchAll(/\b(?:href|src)="([^"]+)"/g)){
    if(url.startsWith('https://')||url.startsWith('#'))continue;
    const p=resolve(dirname(file),url.split('?')[0]);await access(url.endsWith('/')?join(p,'index.html'):p);
  }
}
console.log('Creator pages: RU/EN links and resources OK.');
