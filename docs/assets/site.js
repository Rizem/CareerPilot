'use strict';
const nodes = [...document.querySelectorAll('[data-en]')];
const translations = nodes.map(el => ({el, ru: el.textContent, en: el.dataset.en}));
const toggle = document.querySelector('#language');
let lang = new URLSearchParams(location.search).get('lang') === 'en' ? 'en' : 'ru';
function renderLanguage(){
  document.documentElement.lang=lang;
  for(const item of translations) item.el.textContent=item[lang];
  toggle.textContent=lang==='ru'?'EN':'RU';
  toggle.setAttribute('aria-label',lang==='ru'?'Switch to English':'Переключить на русский');
  document.title=lang==='ru'?'CareerPilot — интеллектуальная платформа управления карьерой':'CareerPilot — intelligent career management platform';
}
toggle.addEventListener('click',()=>{lang=lang==='ru'?'en':'ru';renderLanguage();const url=new URL(location.href);url.searchParams.set('lang',lang);history.replaceState(null,'',url);});
renderLanguage();
