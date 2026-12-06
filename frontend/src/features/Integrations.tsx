import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'

type HHStatus = {configured:boolean;connected:boolean;redirect_uri:string}
type LLMStatus = Record<string,{configured:boolean;model:string|null;consent:boolean}>

export function Integrations() {
  const qc = useQueryClient()
  const hh = useQuery({queryKey:['hh-status'],queryFn:()=>api<HHStatus>('/integrations/hh/status')})
  const llm = useQuery({queryKey:['llm-status'],queryFn:()=>api<LLMStatus>('/integrations/llm/status')})
  const [id,setId]=useState(''), [secret,setSecret]=useState(''), [contact,setContact]=useState(''), [terms,setTerms]=useState(false)
  const [cloud,setCloud]=useState(false), [model,setModel]=useState(''), [url,setUrl]=useState('http://127.0.0.1:11434/v1'), [key,setKey]=useState(''), [consent,setConsent]=useState(false), [message,setMessage]=useState(''), [test,setTest]=useState('')
  const [daily,setDaily]=useState(100000),[monthly,setMonthly]=useState(1000000),[inputPrice,setInputPrice]=useState(''),[outputPrice,setOutputPrice]=useState(''),[costDaily,setCostDaily]=useState(''),[costMonthly,setCostMonthly]=useState('')
  const act = useMutation({mutationFn:async ({path,body}:{path:string;body?:unknown})=>api<Record<string,unknown>>(path,'POST',body),onSuccess:(result)=>{void qc.invalidateQueries();setMessage(JSON.stringify(result));}})
  const send = (path:string,body?:unknown)=>act.mutate({path,body})
  return <>
    <section className="panel"><h2>Подключение HeadHunter</h2><p>Используйте уже зарегистрированное приложение. Отклики и сообщения отключены.</p>
      <p>Redirect URI: <code>{hh.data?.redirect_uri ?? '—'}</code></p>
      <p>Статус: {hh.data?.connected?'Авторизован':hh.data?.configured?'Настроен — требуется авторизация':'Не настроен'}</p>
      <form className="config-form" onSubmit={e=>{e.preventDefault();send('/integrations/hh/config',{client_id:id,client_secret:secret,contact,accepted_terms:terms});setSecret('')}}>
        <label>Client ID<input required value={id} onChange={e=>setId(e.target.value)}/></label>
        <label>Client secret<input type="password" required value={secret} onChange={e=>setSecret(e.target.value)}/></label>
        <label>Контактный email<input type="email" required value={contact} onChange={e=>setContact(e.target.value)}/></label>
        <label className="check"><input type="checkbox" checked={terms} onChange={e=>setTerms(e.target.checked)}/> Принимаю <a href="https://hh.ru/account/agreement" target="_blank" rel="noreferrer">Соглашение об оказании услуг по содействию в трудоустройстве (оферта)</a></label>
        <button type="submit" disabled={act.isPending||!terms}>Сохранить в защищённом хранилище</button>
      </form>
      <div className="top-actions"><button disabled={!hh.data?.configured||act.isPending} onClick={()=>act.mutate({path:'/integrations/hh/authorize'},{onSuccess:r=>{if(typeof r.url==='string' && r.url.startsWith('https://hh.ru/oauth/authorize?')) window.location.assign(r.url)}})}>Авторизация OAuth</button><button disabled={!hh.data?.connected||act.isPending} onClick={()=>send('/integrations/hh/probe')}>Проверить read API</button><button disabled={!hh.data?.configured||act.isPending} onClick={()=>send('/integrations/hh/disconnect')}>Отключить</button></div>
    </section>
    <section className="panel"><h2>LLM: локальная и облачная</h2><p>Облачная обработка доступна только для собственных материалов с согласием. HH и производные данные остаются локальными.</p>
      <p>Локальная: {llm.data?.local_llm?.model ?? 'не настроена'} · Облачная: {llm.data?.cloud?.model ?? 'не настроена'}</p>
      <form className="config-form" onSubmit={e=>{e.preventDefault();send('/integrations/llm/config',{base_url:url,model,api_key:key,cloud,consent,daily_token_budget:daily,monthly_token_budget:monthly,input_price_microusd_per_million:inputPrice?Math.round(Number(inputPrice)*1000000):null,output_price_microusd_per_million:outputPrice?Math.round(Number(outputPrice)*1000000):null,daily_cost_cap_microusd:costDaily?Math.round(Number(costDaily)*1000000):null,monthly_cost_cap_microusd:costMonthly?Math.round(Number(costMonthly)*1000000):null});setKey('')}}>
        <label>Режим<select value={cloud?'cloud':'local'} onChange={e=>{const selected=e.target.value==='cloud';setCloud(selected);setUrl(selected?'https://api.openai.com/v1':'http://127.0.0.1:11434/v1');setConsent(false)}}><option value="local">Локальный (Ollama / LM Studio)</option><option value="cloud">Облачный OpenAI-compatible</option></select></label>
        <label>Base URL<input required value={url} onChange={e=>setUrl(e.target.value)}/></label><label>Модель<input required value={model} onChange={e=>setModel(e.target.value)}/></label><label>API key<input type="password" value={key} required={cloud} onChange={e=>setKey(e.target.value)}/></label>
        {cloud&&<label className="check"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> Разрешаю передачу только собственных материалов выбранному провайдеру</label>}
        {cloud&&<><label>Токены в день<input type="number" min={0} value={daily} onChange={e=>setDaily(Number(e.target.value))}/></label><label>Токены в месяц<input type="number" min={0} value={monthly} onChange={e=>setMonthly(Number(e.target.value))}/></label><label>Цена входа USD/1M токенов<input type="number" min="0" step="any" value={inputPrice} onChange={e=>setInputPrice(e.target.value)}/></label><label>Цена выхода USD/1M токенов<input type="number" min="0" step="any" value={outputPrice} onChange={e=>setOutputPrice(e.target.value)}/></label><label>Дневной бюджет USD (необязательно)<input type="number" min="0" step="any" value={costDaily} onChange={e=>setCostDaily(e.target.value)}/></label><label>Месячный бюджет USD (необязательно)<input type="number" min="0" step="any" value={costMonthly} onChange={e=>setCostMonthly(e.target.value)}/></label></>}
        <button type="submit" disabled={act.isPending}>Сохранить провайдер</button>
      </form>
      <form className="config-form" onSubmit={e=>{e.preventDefault();send('/integrations/llm/test',{cloud,text:test})}}><label>Проверка модели (только собственный текст без HH данных)<input required value={test} onChange={e=>setTest(e.target.value)}/></label><button disabled={act.isPending||!(cloud?llm.data?.cloud?.configured:llm.data?.local_llm?.configured)}>Проверить выбранную модель</button></form>
    </section>
    {act.isError&&<p className="notice error" role="alert">{act.error.message}</p>}{message&&<pre className="panel" role="status">{message}</pre>}
  </>
}
