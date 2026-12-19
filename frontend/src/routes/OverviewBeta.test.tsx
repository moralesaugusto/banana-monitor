import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import type { OverviewProblems } from '../api/overview'
import { queryClient } from '../lib/queryClient'
import { server } from '../test/mswServer'
import { OverviewPage } from './OverviewPage'

const PROBLEMS: OverviewProblems = {
  problems: [
    {
      key: 'disk',
      level: 'urgent',
      title: 'A disk is almost full',
      why: 'Programs may stop.',
      fix: 'sudo du',
      found_by: ['Banana'],
      evidence: [{ host: 'db01', ip: '10.0.0.3', device_id: 3, proof: 'Disk / 98% full', run_id: 7 }],
    },
    {
      key: 'updates',
      level: 'soon',
      title: '2 hosts have updates waiting to be installed',
      why: '',
      fix: '',
      found_by: ['Banana', 'Health Inspector'],
      evidence: [
        { host: 'pc', ip: '10.0.0.4', device_id: 4, proof: '3 pending updates', run_id: 7 },
        { host: 'pc', ip: '10.0.0.5', device_id: 5, proof: '4 pending updates', run_id: 7 },
      ],
    },
    { key: 'reboot', level: 'later', title: 'A restart is needed', why: '', fix: '', found_by: ['Banana'], evidence: [] },
  ],
  hosts: [
    { device_id: 3, name: 'db01', ip: '10.0.0.3', state: 'urgent', label: 'Disk / 98% full' },
    { device_id: 6, name: 'mystery', ip: '10.0.0.6', state: 'not_assessed', label: 'Not assessed' },
  ],
  agents: [{ name: 'bellaco', label: 'Health Inspector', did: 'Logged in to 5 hosts, found 3 problems' }],
  last_checked: new Date(Date.now() - 8 * 60_000).toISOString(),
  last_run_seconds: 420,
}

function renderPage(problems = PROBLEMS, beta = true) {
  const sent: unknown[] = []
  let settings = { setup_dismissed: true, overview_beta: beta }
  server.use(
    http.get('/api/overview/problems', () => HttpResponse.json(problems)),
    http.get('/api/system/discovery-settings', () => HttpResponse.json(settings)),
    http.put('/api/system/discovery-settings', async ({ request }) => {
      const body = (await request.json()) as Partial<typeof settings>
      sent.push(body)
      settings = { ...settings, ...body }
      return HttpResponse.json(settings)
    }),
  )
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return sent
}

describe('OverviewBeta', () => {
  beforeEach(() => queryClient.clear())

  it('counts what needs attention now and says how much was not assessed', async () => {
    renderPage()
    expect(await screen.findByRole('heading', { level: 1, name: '2 things need your attention' })).toBeInTheDocument()
    expect(screen.getByText(/8 minutes ago\. 1 of 2 hosts could not be assessed/)).toBeInTheDocument()
    expect(screen.getByText('Logged in to 5 hosts, found 3 problems')).toBeInTheDocument()
    expect(screen.getByText('2 hosts, found by Banana and Health Inspector')).toBeInTheDocument() // same name, two addresses
  })

  it('opens the first problem with its evidence, and one at a time', async () => {
    renderPage()
    expect(await screen.findByText('Programs may stop.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'See every step of run #7' })).toHaveAttribute('href', '/ai/runs/7')

    await userEvent.click(screen.getByRole('button', { name: /updates waiting/ }))
    expect(screen.queryByText('Programs may stop.')).not.toBeInTheDocument()
    expect(screen.getByText('4 pending updates')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /updates waiting/ }))
    expect(screen.queryByText('4 pending updates')).not.toBeInTheDocument()
  })

  it('does not claim all is well before anything was checked', async () => {
    renderPage({ problems: [], hosts: [], agents: [], last_checked: null, last_run_seconds: null })
    expect(await screen.findByRole('heading', { name: 'Nothing has been checked yet' })).toBeInTheDocument()
  })

  it('keeps the setup wizard within reach', async () => {
    renderPage()
    expect(await screen.findByRole('link', { name: 'Run again' })).toHaveAttribute('href', '/setup')
    expect(screen.getByText('Setup wizard')).toBeInTheDocument()
  })

  it('switches on from the classic Overview and back', async () => {
    const sent = renderPage(PROBLEMS, false)
    await userEvent.click(await screen.findByRole('button', { name: 'Try the new Overview (beta)' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Back to the classic Overview' }))
    expect(await screen.findByRole('button', { name: 'Try the new Overview (beta)' })).toBeInTheDocument()
    expect(sent).toEqual([{ overview_beta: true }, { overview_beta: false }])
  })
})
