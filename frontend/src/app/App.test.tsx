import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { App } from './App'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('shows demo data, persists a local favorite through the API, and toggles pause', async () => {
  let favorite = false, paused = false
  const calls: string[] = []
  vi.stubGlobal('fetch', vi.fn(async (path: string, init: RequestInit) => {
    calls.push(`${init.method} ${path}`)
    const result = (value: unknown) => new Response(JSON.stringify(value), { status: 200 })
    if (path.endsWith('/status')) return result({mode:'mock',dry_run:true,paused,timezone:'UTC',vacancies:1,favorites:Number(favorite),external_writes_enabled:false,hh_provider:'mock',llm_provider:'mock'})
    if (path.includes('/vacancies?')) return result([{id:1,external_id:'demo-1',title:'Руководитель IT',employer:'Демо: Компания',area:'Пример города',remote:true,salary_from_net:null,salary_to_net:null,description:'Демо',provenance:'DEMO',fit_score:80,explanation:'Синтетическая оценка',favorite}])
    if (path.endsWith('/favorites/1')) { favorite = init.method === 'POST'; return result({favorite}) }
    if (path.endsWith('/settings/pause')) { paused = true; return result({paused}) }
    return result([])
  }))
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><App/></QueryClientProvider>)
  expect(screen.getByText('Демонстрационные данные.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button',{name:'Открыть вакансии'}))
  expect(await screen.findByRole('heading',{name:'Руководитель IT'})).toBeInTheDocument()
  expect(screen.getByText('Не указана')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button',{name:'В закладки'}))
  expect(await screen.findByRole('button',{name:'Убрать закладку'})).toHaveAttribute('aria-pressed','true')
  fireEvent.click(screen.getByRole('button',{name:'Пауза'}))
  await waitFor(() => expect(screen.getByText('Глобальная пауза включена.')).toBeInTheDocument())
  expect(calls).toContain('POST /api/v1/favorites/1')
  expect(calls).toContain('POST /api/v1/settings/pause')
})
