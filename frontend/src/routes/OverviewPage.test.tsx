import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import type { Device, Service } from '../api/types'
import type { OverviewSummary } from '../api/overview'
import { queryClient } from '../lib/queryClient'
import { server } from '../test/mswServer'
import { OverviewPage } from './OverviewPage'

function renderPage() {
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const overview: OverviewSummary = {
  attention: { services_to_review: 0, approvals: 0, failed_run_id: null, alerts_missing: false },
  devices: { up: 10, down: 2, degraded: 1, unknown: 0 },
  services: { up: 8, down: 1, degraded: 0, unknown: 0 },
  integrations_ok: 2,
  integrations_error: 1,
  firing_alerts: [],
  recent_events: [
    {
      id: 1,
      ts: '2026-11-17T10:00:00Z',
      source: 'device',
      severity: 'info',
      category: 'status',
      message: 'Device came up',
      related_entity_type: null,
      related_entity_id: null,
    },
  ],
}

const device: Device = {
  id: 1,
  site_id: 1,
  network_id: null,
  hostname: null,
  display_name: 'router.lan',
  primary_ip: '192.168.1.1',
  device_type: 'other',
  status: 'down',
  managed: true,
  tags: [],
  notes: null,
  first_seen_at: '2026-01-01T00:00:00Z',
  last_seen_at: null,
  inactive: false,
}

const service: Service = {
  id: 1,
  device_id: 1,
  name: '192.168.1.1:443',
  service_type: 'https',
  config: {},
  status: 'up',
  managed: true,
  port: 443,
  source: 'manual',
  fingerprint: null,
  last_checked_at: '2026-11-17T10:00:00Z',
  last_latency_ms: 123.4,
  device_vendor: null,
}

function mockDashboard() {
  server.use(
    http.get('/api/overview', () => HttpResponse.json(overview)),
    http.get('/api/overview/health-trend', () => HttpResponse.json({ buckets: [] })),
    http.get('/api/devices', () => HttpResponse.json([device])),
    http.get('/api/services', () => HttpResponse.json([service])),
  )
}

describe('OverviewPage', () => {
  beforeEach(() => queryClient.clear())

  it('shows a loading state before the summary arrives', () => {
    server.use(http.get('/api/overview', () => new Promise(() => {})))
    renderPage()
    expect(screen.getByText('Loading…')).toBeInTheDocument()
  })

  it('splits the dashboard into separate bento cards, each with its own data', async () => {
    mockDashboard()
    renderPage()

    expect(await screen.findByText('Network overview')).toBeInTheDocument()
    expect(screen.getByText('24h health trend')).toBeInTheDocument()
    expect(screen.getByText('Down or degraded')).toBeInTheDocument()
    expect(screen.getByText('Slowest services')).toBeInTheDocument()
    expect(screen.getByText('Recent events')).toBeInTheDocument()

    // Down or degraded: the down device shows up with a link to its detail page.
    const brokenLink = await screen.findByRole('link', { name: /router\.lan/ })
    expect(brokenLink).toHaveAttribute('href', '/devices/1')

    // Slowest services: the up service with latency shows up with its latency.
    expect(await screen.findByText('192.168.1.1:443')).toBeInTheDocument()
    expect(screen.getByText('123 ms')).toBeInTheDocument()

    // Recent events: the event message is shown.
    expect(screen.getByText(/Device came up/)).toBeInTheDocument()
  })

  it('shows the computed health score and no pending alerts when none are firing', async () => {
    mockDashboard()
    renderPage()

    // devices: 10 up, 2 down, 1 degraded -> (10 + 0.5)/13 = ~81%; services: 8 up, 1 down -> 8/9 = ~89%; avg ~85
    expect(await screen.findByRole('img', { name: /Health score: 85/ })).toBeInTheDocument()
    expect(screen.getByText('No pending alerts.')).toBeInTheDocument()
  })

  it('lists what waits for a human, each with one button, and nothing when all is done', async () => {
    mockDashboard()
    const { unmount } = renderPage()
    expect(await screen.findByText('Network overview')).toBeInTheDocument()
    expect(screen.queryByText('Needs your attention')).not.toBeInTheDocument()
    unmount()

    queryClient.clear()
    server.use(
      http.get('/api/overview', () =>
        HttpResponse.json({
          ...overview,
          attention: { services_to_review: 37, approvals: 1, failed_run_id: 4, alerts_missing: true },
        }),
      ),
    )
    renderPage()
    expect(await screen.findByText('37 services found and not monitored yet')).toBeInTheDocument()
    expect(screen.getByText('1 agent request waits for your approval')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Review' })).toHaveAttribute('href', '/discovery')
    expect(screen.getByRole('link', { name: 'Answer' })).toHaveAttribute('href', '/ai/messages')
    expect(screen.getByRole('link', { name: 'See what happened' })).toHaveAttribute('href', '/ai/runs/4')
    expect(screen.getByRole('link', { name: 'Add an alert' })).toHaveAttribute('href', '/alerts')
  })

  it('names the device behind a pending alert', async () => {
    mockDashboard()
    const alert = {
      id: 1, alert_rule_id: 1, entity_type: 'device', entity_id: 1, state: 'firing',
      state_changed_at: '2026-11-17T10:00:00Z', last_evaluated_at: null,
    }
    server.use(http.get('/api/overview', () => HttpResponse.json({ ...overview, firing_alerts: [alert] })))
    renderPage()
    await waitFor(() => expect(screen.getAllByText('router.lan')).toHaveLength(2)) // the alert and "Down or degraded"
    expect(screen.queryByText('device #1')).not.toBeInTheDocument()
  })

  it('keeps the wizard within reach after setup, with how much of it is done', async () => {
    mockDashboard()
    server.use(
      http.get('/api/networks', () => HttpResponse.json([{ id: 1 }])),
      http.get('/api/integrations', () => HttpResponse.json([])),
      http.get('/api/alerts/rules', () => HttpResponse.json([])),
      http.get('/api/ai-mode/settings', () => HttpResponse.json({ enabled: false })),
    )
    renderPage()
    expect(await screen.findByRole('link', { name: 'Run again' })).toHaveAttribute('href', '/setup')
    expect(await screen.findByText('2 of 7 steps done')).toBeInTheDocument() // the network and a monitored service
  })

  it('offers the setup wizard until it is dismissed', async () => {
    mockDashboard()
    let sent: unknown
    server.use(
      http.get('/api/system/discovery-settings', () => HttpResponse.json({ setup_dismissed: false })),
      http.put('/api/system/discovery-settings', async ({ request }) => {
        sent = await request.json()
        return HttpResponse.json({ setup_dismissed: true })
      }),
    )
    renderPage()

    expect(await screen.findByRole('link', { name: 'Start setup' })).toHaveAttribute('href', '/setup')
    await userEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
    await waitFor(() => expect(screen.queryByText('Set up Banana')).not.toBeInTheDocument())
    expect(sent).toEqual({ setup_dismissed: true })
  })

  it.each([
    [{ enabled: false }, {}, 'Off', /switched off/],
    [{ enabled: true }, {}, 'No run yet', /have not run yet/],
    [{ enabled: true }, { run: { id: 2, paused: false }, agents: [{ state: 'working' }, { state: 'waiting' }] }, 'Running', /1 agent working/],
    [{ enabled: true }, { last_run: { status: 'error', error: 'Model server unreachable' } }, 'Last run failed', /Model server unreachable/],
    [{ enabled: true }, { last_run: { status: 'done', started_at: '2026-12-17T10:00:00Z', finished_at: '2026-12-17T10:20:00Z' } }, 'Healthy', /last run finished/],
  ])('shows the AI agents tile below the network overview: %o %o', async (settings, status, label, detail) => {
    mockDashboard()
    server.use(
      http.get('/api/ai-mode/settings', () => HttpResponse.json({ llm_provider: 'ollama', llm_model: 'qwen', ...settings })),
      http.get('/api/ai-mode/status', () =>
        HttpResponse.json({
          ai_enabled: settings.enabled,
          run: null,
          last_run: null,
          agents: [],
          schedule: { schedule_enabled: true, schedule_interval_seconds: 3600, next_run_at: null },
          ...status,
        }),
      ),
    )
    renderPage()
    expect(await screen.findByText('AI agents')).toBeInTheDocument()
    expect(screen.getByText(label)).toBeInTheDocument()
    expect(screen.getByText(detail)).toBeInTheDocument()
    if (settings.enabled) {
      expect(screen.getByText('On, 1 hour between runs')).toBeInTheDocument()
      expect(screen.getByText('qwen')).toBeInTheDocument()
    }
  })
})
