import { useState } from 'react'
import * as Tabs from '@radix-ui/react-tabs'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type AuditEvent, type Capability, type Status, type Vacancy } from '../lib/api'
import { Integrations } from '../features/Integrations'
import { Search } from '../features/Search'
import { Resumes } from '../features/Resumes'
import { Applications } from '../features/Applications'
import { Analytics } from '../features/Analytics'
import { Inbox } from '../features/Inbox'
import { Operations } from '../features/Operations'

const money = new Intl.NumberFormat('ru-RU')
function salary(item: Vacancy): string {
  if (item.salary_from_net === null && item.salary_to_net === null) return item.salary_visibility === 'published' ? 'Опубликована, net неизвестен' : 'Не указана'
  if (item.salary_from_net === null) return `до ${money.format(item.salary_to_net!)} ₽ net`
  if (item.salary_to_net === null) return `от ${money.format(item.salary_from_net)} ₽ net`
  return `${money.format(item.salary_from_net)}–${money.format(item.salary_to_net)} ₽ net`
}

const features: Record<string, string> = {
  search_vacancies: 'Поиск вакансий', vacancy_details: 'Карточки вакансий', employer_details: 'Работодатели',
  list_resumes: 'Мои резюме', list_negotiations: 'История откликов', list_favorites: 'Избранное (чтение)',
  write_favorites: 'Избранное (запись)', apply: 'Отправка откликов', read_chats: 'Переписка (чтение)',
  send_message: 'Отправка сообщений', write_resume: 'Публикация резюме', raise_resume: 'Поднятие резюме',
}
const actionLabels: Record<string, string> = { demo_refresh: 'Обновление каталога', favorite_add: 'Добавлена закладка', favorite_remove: 'Удалена закладка', pause: 'Пауза', resume: 'Продолжение' }

export function App() {
  const [query, setQuery] = useState('')
  const [onlyFavorites, setOnlyFavorites] = useState(false)
  const [tab, setTab] = useState('overview')
  const qc = useQueryClient()
  const status = useQuery({ queryKey: ['status'], queryFn: () => api<Status>('/status') })
  const vacancies = useQuery({ queryKey: ['vacancies', query, onlyFavorites], queryFn: () => api<Vacancy[]>(`/vacancies?${new URLSearchParams({ q: query, favorites_only: String(onlyFavorites) })}`) })
  const capabilities = useQuery({ queryKey: ['capabilities'], queryFn: () => api<Capability[]>('/capabilities') })
  const audit = useQuery({ queryKey: ['audit'], queryFn: () => api<AuditEvent[]>('/audit') })
  const mutate = useMutation({ mutationFn: ({ path, method }: { path: string; method?: string }) => api(path, method ?? 'POST'), onSuccess: () => { void qc.invalidateQueries() } })
  const data = status.data
  const busy = mutate.isPending
  return (
    <Tabs.Root className="layout" value={tab} onValueChange={setTab} orientation="vertical">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">CP</span><div><strong>CareerPilot</strong><small>Личный карьерный помощник</small></div></div>
        <div className="nav-heading">РАБОЧЕЕ ПРОСТРАНСТВО</div>
        <Tabs.List aria-label="Разделы приложения" className="nav">
          <Tabs.Trigger value="overview">Обзор</Tabs.Trigger>
          <Tabs.Trigger value="search">Поиск</Tabs.Trigger>
          <Tabs.Trigger value="vacancies">Вакансии</Tabs.Trigger>
          <Tabs.Trigger value="resumes">Резюме</Tabs.Trigger>
          <Tabs.Trigger value="applications">Отклики</Tabs.Trigger>
          <Tabs.Trigger value="analytics">Аналитика</Tabs.Trigger>
          <Tabs.Trigger value="inbox">Переписка</Tabs.Trigger>
          <Tabs.Trigger value="operations">Автономность</Tabs.Trigger>
          <Tabs.Trigger value="capabilities">Интеграции</Tabs.Trigger>
          <Tabs.Trigger value="audit">Журнал</Tabs.Trigger>
        </Tabs.List>
        <div className="sidebar-foot"><span className="dot" /> Локальное хранилище<br/><small>v0.2 · Dry Run</small></div>
      </aside>
      <main className="main">
        <header className="topbar"><div><span className="eyebrow">CAREERPILOT / ЛОКАЛЬНЫЙ РЕЖИМ</span><h1>{({overview:'Обзор',search:'Поиск',vacancies:'Вакансии',resumes:'Резюме',applications:'Отклики',analytics:'Аналитика',inbox:'Переписка',operations:'Автономность',capabilities:'Интеграции',audit:'Журнал'} as Record<string,string>)[tab]}</h1></div><div className="top-actions"><span className="pill">Dry Run</span><button disabled={!data || busy} onClick={() => mutate.mutate({path: data?.paused ? '/settings/resume' : '/settings/pause'})}>{data?.paused ? 'Продолжить' : 'Пауза'}</button></div></header>
        <div className="notice"><strong>Демонстрационные данные.</strong> Метка DEMO означает вымышленные вакансии; HH API — полученные через подтверждённый read доступ. Внешние записи отключены.</div>
        {mutate.isError && <p role="alert" className="notice error">{mutate.error.message}</p>}
        {status.isError && <p role="alert" className="notice error">Локальный сервер недоступен. Проверьте запуск CareerPilot.</p>}
        {data?.paused && <p role="status" className="notice">Глобальная пауза включена.</p>}
        <Tabs.Content value="overview">
          <div className="intro"><h2>Ваш карьерный поиск</h2><p>Локальная база, контроль действий и прозрачные результаты. Начните с каталога.</p></div>
          <div className="metrics"><article><span>Вакансии в каталоге</span><strong>{data?.vacancies ?? '—'}</strong><small>Демонстрационная выборка</small></article><article><span>Локальные закладки</span><strong>{data?.favorites ?? '—'}</strong><small>Не синхронизируются с hh</small></article><article><span>Внешние записи</span><strong className="success">Заблокированы</strong><small>Разрешение и права обязательны</small></article><article><span>Состояние</span><strong>{data ? (data.paused ? 'Пауза' : 'Готов') : '—'}</strong><small>{data?.timezone ?? 'Часовой пояс'}</small></article></div>
          <section className="panel"><h2>Подключения</h2><div className="connection"><div><strong>HeadHunter</strong><p>Официальный OAuth и read-only probe в интеграциях.</p></div><span className="pill muted">Read-only</span></div><div className="connection"><div><strong>AI-провайдер</strong><p>Локальные и облачные адаптеры с контролем происхождения данных.</p></div></div><button onClick={() => setTab('capabilities')}>Проверить возможности</button></section>
          <section className="panel"><h2>Каталог</h2><p>Просматривайте синтетические карточки, сохраняйте закладки и проверяйте обновления.</p><button className="primary" onClick={() => setTab('vacancies')}>Открыть вакансии</button></section>
        </Tabs.Content>
        <Tabs.Content value="search"><Search/></Tabs.Content>
        <Tabs.Content value="resumes"><Resumes/></Tabs.Content>
        <Tabs.Content value="applications"><Applications/></Tabs.Content>
        <Tabs.Content value="analytics"><Analytics/></Tabs.Content>
        <Tabs.Content value="inbox"><Inbox/></Tabs.Content>
        <Tabs.Content value="operations"><Operations/></Tabs.Content>
        <Tabs.Content value="vacancies">
          <div className="section-head"><div><h2>Каталог вакансий</h2><p>Оценки синтетические, не измеряют реальное соответствие.</p></div><button disabled={busy} onClick={() => mutate.mutate({path:'/demo/refresh'})}>Обновить демоданные</button></div>
          <div className="filters"><label>Поиск<input placeholder="Должность или компания" value={query} onChange={event => setQuery(event.target.value)}/></label><label className="check"><input type="checkbox" checked={onlyFavorites} onChange={event => setOnlyFavorites(event.target.checked)}/> Только закладки</label></div>
          {vacancies.isPending && <p role="status">Загрузка каталога…</p>}
          {vacancies.isError && <p role="alert" className="notice error">{vacancies.error.message}</p>}
          {vacancies.data?.length === 0 && <p className="panel">Ничего не найдено. Измените фильтр поиска.</p>}
          <div className="catalog">{vacancies.data?.map(item => <article className="vacancy" key={item.id}><div className="vacancy-heading"><span className="eyebrow">{item.employer}</span><span className="pill muted">{item.provenance}</span></div><h3>{item.title}</h3><p className="salary">{salary(item)}</p><p>{item.area} · {item.remote ? 'Удалённо' : item.remote_known===false?'Неизвестно':'Не удалённо'}</p><p>{item.description}</p><div className="score"><span>{item.provenance==='DEMO'?'Демо Fit':'Оценка профиля в разделе поиска'} <strong>{item.fit_score ?? '—'}</strong>{item.fit_score !== null && '/100'}</span>{item.fit_score !== null && <progress value={item.fit_score} max={100} aria-label="Демонстрационная оценка"/>}</div><p className="small">{item.explanation}</p><button aria-pressed={item.favorite} disabled={busy} onClick={() => mutate.mutate({path:`/favorites/${item.id}`,method:item.favorite ? 'DELETE':'POST'})}>{item.favorite ? 'Убрать закладку' : 'В закладки'}</button></article>)}</div>
        </Tabs.Content>
        <Tabs.Content value="capabilities"><Integrations/><section className="panel"><h2>Возможности hh.ru</h2><p>Статусы фактического read probe. Никакие разрешения не предполагаются.</p>{capabilities.isPending && <p>Загрузка…</p>}{capabilities.isError && <p role="alert">{capabilities.error.message}</p>}<div className="table-wrap"><table><thead><tr><th>Возможность</th><th>Статус</th><th>Альтернатива</th></tr></thead><tbody>{capabilities.data?.map(item => <tr key={item.feature}><td>{features[item.feature] ?? item.feature}</td><td><span className="pill muted">{item.status === 'untested' ? 'Не проверено' : item.status}</span></td><td>{item.fallback}</td></tr>)}</tbody></table></div></section></Tabs.Content>
        <Tabs.Content value="audit"><section className="panel"><h2>Журнал локальных действий</h2><p>События сохраняются в SQLite. Секретов и текста облачных запросов здесь нет.</p>{audit.isError && <p role="alert">{audit.error.message}</p>}<div className="table-wrap"><table><thead><tr><th>Действие</th><th>Время</th><th>Причина</th></tr></thead><tbody>{audit.data?.map(item => <tr key={item.id}><td>{actionLabels[item.action] ?? item.action}</td><td>{new Date(item.created_at).toLocaleString('ru-RU',{timeZone:data?.timezone ?? 'UTC'})}</td><td>{item.reason}</td></tr>)}</tbody></table></div></section></Tabs.Content>
      </main>
    </Tabs.Root>
  )
}
