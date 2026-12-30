import { fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { err, fakeApi, renderAt, USER } from '../../test/server'

afterEach(() => vi.unstubAllGlobals())

const ME = 'GET /api/v1/auth/me'
const CHECK = 'GET /api/v1/auth/demo'
const START = 'POST /api/v1/auth/demo'
const anon = err(401, 'auth_required', 'Please log in.')
const on = { status: 200, body: { available: true } }
const visitor = {
  status: 200,
  body: { ...USER, email: 'visitor-1@demo.invalid', demo_ends_at: new Date().toISOString() },
}

describe('demo', () => {
  it('is hidden when the server has it switched off', async () => {
    const { calls } = fakeApi({ [ME]: anon })
    renderAt('/login')
    await waitFor(() => expect(calls).toContain(CHECK))
    expect(screen.queryByRole('button', { name: 'Open demo' })).toBeNull()
  })

  // '/' is what the plain address of the app sends (live app, 2026-12-30)
  it.each(['/login', '/login?next=%2F'])('opens on the new scan page from %s', async (path) => {
    let started = false
    fakeApi({
      [ME]: () => (started ? visitor : anon),
      [CHECK]: on,
      [START]: () => {
        started = true
        return { status: 204 }
      },
    })
    const { router } = renderAt(path)
    fireEvent.click(await screen.findByRole('button', { name: 'Open demo' }))
    await screen.findByRole('heading', { name: 'New scan' })
    expect(router.state.location.pathname).toBe('/scans/new')
    expect(screen.getByText(/Use invented data only/)).toBeTruthy()

    const sample = screen.getByRole('button', { name: 'Bank message' })
    fireEvent.click(sample)
    expect(sample.getAttribute('aria-pressed')).toBe('true')
    const box = screen.getByLabelText('Or paste text') as HTMLTextAreaElement
    expect(box.value).toContain('KYC update')
    expect(box.maxLength).toBe(5000)
  })

  it('shows the server message when the demo is full', async () => {
    fakeApi({
      [ME]: anon,
      [CHECK]: on,
      [START]: err(503, 'busy', 'Service busy. Try again shortly.'),
    })
    renderAt('/login')
    fireEvent.click(await screen.findByRole('button', { name: 'Open demo' }))
    expect((await screen.findByRole('alert')).textContent).toBe('Service busy. Try again shortly.')
  })

  it('shows normal users no demo notice or samples', async () => {
    fakeApi({ [ME]: { status: 200, body: USER } })
    renderAt('/scans/new')
    await screen.findByRole('heading', { name: 'New scan' })
    expect(screen.queryByText(/This is a demo/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Bank message' })).toBeNull()
  })
})
