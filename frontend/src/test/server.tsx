import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { vi } from 'vitest'
import { createQueryClient } from '../app/queryClient'
import { routes } from '../app/routes'
import { ToastProvider } from '../ui/Toast'

type Reply = { status: number; body?: unknown }
/** Every login screen asks this; the demo is off unless a test turns it on. */
const DEMO_CHECK = 'GET /api/v1/auth/demo'
const DEMO_OFF: Reply = { status: 200, body: { available: false } }

type Handler = (init: RequestInit | undefined) => Reply

export const USER = { id: 1, email: 'asha.rao@example.com', role: 'user', demo_ends_at: null }
export const ADMIN = { id: 2, email: 'boss@example.com', role: 'admin', demo_ends_at: null }
export const err = (
  status: number,
  code: string,
  message: string,
  field: string | null = null,
) => ({
  status,
  body: { error: { code, message, field, request_id: 'r1' } },
})

/** Fake API: "METHOD /path" -> reply. Unknown calls fail the test loudly. */
export function fakeApi(handlers: Record<string, Handler | Reply>) {
  const calls: string[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${String(input)}`
    calls.push(key)
    const h = handlers[key] ?? (key === DEMO_CHECK ? DEMO_OFF : undefined)
    if (!h) throw new Error(`unexpected request ${key}`)
    const r = typeof h === 'function' ? h(init) : h
    const body = r.body === undefined ? null : JSON.stringify(r.body)
    return new Response(r.status === 204 ? null : body, { status: r.status })
  })
  vi.stubGlobal('fetch', fetchMock)
  return { calls, fetchMock }
}

export function renderAt(path: string) {
  const client = createQueryClient()
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const view = render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { client, router, container: view.container }
}
