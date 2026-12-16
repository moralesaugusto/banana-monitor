import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { queryClient } from '../lib/queryClient'
import { server } from '../test/mswServer'
import { SetupPage } from './SetupPage'

function renderStep(step = '') {
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/setup${step && `?step=${step}`}`]}>
        <SetupPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('SetupPage', () => {
  beforeEach(() => {
    queryClient.clear()
    for (const path of ['networks', 'networks/suggestions', 'integrations', 'devices', 'services', 'alerts/rules', 'discovery/candidates', 'ssh-host-keys']) {
      server.use(http.get(`/api/${path}`, () => HttpResponse.json([])))
    }
    server.use(
      http.get('/api/ai-mode/settings', () =>
        HttpResponse.json({ enabled: false, llm_provider: 'ollama', llm_base_url: 'http://localhost:11434/v1', llm_model: 'a' }),
      ),
      http.get('/api/telegram/config', () => HttpResponse.json({ enabled: false, token_set: false, chat_ids: [] })),
    )
  })

  it('adds the detected network and marks the step done', async () => {
    const networks: object[] = []
    server.use(
      http.get('/api/networks', () => HttpResponse.json(networks)),
      http.get('/api/networks/suggestions', () => HttpResponse.json([{ interface: 'eth0', cidr: '10.0.0.0/24' }])),
      http.post('/api/networks', async ({ request }) => {
        const body = (await request.json()) as object
        networks.push({ id: 1, ...body })
        return HttpResponse.json(networks[0], { status: 201 })
      }),
    )
    renderStep()
    expect(screen.getByRole('button', { name: 'Skip' })).toBeInTheDocument()
    await userEvent.click(await screen.findByRole('button', { name: 'Use 10.0.0.0/24' }))
    expect(await screen.findByRole('button', { name: 'Next' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Use 10.0.0.0/24' })).not.toBeInTheDocument()
    expect(networks).toEqual([{ id: 1, name: 'Home', cidr: '10.0.0.0/24' }])
  })

  it('saves a login as a wallet entry and keeps the line breaks of a pasted key', async () => {
    let credential: { secret: Record<string, unknown> } | undefined
    let integration: unknown
    server.use(
      http.get('/api/integrations/types', () =>
        HttpResponse.json([
          {
            type_key: 'generic_ssh',
            display_name: 'Generic (SSH)',
            config_schema: {},
            credential_schema: {
              type: 'object',
              required: ['username'],
              properties: { username: { type: 'string' }, private_key: { type: 'string' } },
            },
          },
        ]),
      ),
      http.post('/api/credentials', async ({ request }) => {
        credential = (await request.json()) as typeof credential
        return HttpResponse.json({ id: 7 }, { status: 201 })
      }),
      http.post('/api/integrations', async ({ request }) => {
        integration = await request.json()
        return HttpResponse.json({ id: 1 }, { status: 201 })
      }),
    )
    renderStep('credentials')
    await userEvent.type(await screen.findByLabelText(/username/), 'monitor')
    await userEvent.click(screen.getByLabelText(/private_key/))
    await userEvent.paste('line one\nline two')
    await userEvent.click(screen.getByRole('button', { name: 'Save login' }))

    await waitFor(() => expect(integration).toBeDefined())
    expect(credential?.secret).toEqual({ username: 'monitor', private_key: 'line one\nline two' })
    expect(integration).toEqual({
      integration_type: 'generic_ssh',
      name: 'Generic (SSH) monitor',
      config: {},
      credential_id: 7,
    })
  })

  it('monitors only the ticked services, by default the web pages that answered normally', async () => {
    const accepted: string[] = []
    server.use(
      http.get('/api/discovery/candidates', () =>
        HttpResponse.json([
          { id: 1, raw_attributes: { ip: '10.0.0.2', port: 80, protocol: 'http', http: { status_code: '200' } } },
          { id: 3, raw_attributes: { ip: '10.0.0.3', port: 80, protocol: 'http', http: { status_code: '403' } } },
          { id: 4, raw_attributes: { ip: '10.0.0.3', port: 443, protocol: 'https' } },
          { id: 2, raw_attributes: { ip: '10.0.0.2', port: 22, protocol: 'tcp' } },
        ]),
      ),
      http.post('/api/discovery/candidates/:id/accept-service', ({ params }) => {
        accepted.push(String(params.id))
        return HttpResponse.json({}, { status: 201 })
      }),
    )
    renderStep('review')
    await userEvent.click(await screen.findByRole('button', { name: 'Monitor 1 selected' }))
    await waitFor(() => expect(accepted).toEqual(['1']))
  })

  it('creates the recommended rules, skipping one that exists and leaving the noisy one out', async () => {
    const created: string[] = []
    server.use(
      http.get('/api/alerts/rules', () => HttpResponse.json([{ id: 1, condition_type: 'service_down', enabled: true }])),
      http.post('/api/alerts/rules', async ({ request }) => {
        created.push(((await request.json()) as { condition_type: string }).condition_type)
        return HttpResponse.json({}, { status: 201 })
      }),
    )
    renderStep('alerts')
    await userEvent.click(await screen.findByRole('button', { name: 'Add 2 rules' }))
    await waitFor(() => expect(created).toEqual(['integration_failing', 'disk_usage_high']))
  })

  it.each([
    ['without an API key', '', undefined, null],
    ['with an API key, stored as a credential', 'sk-local', 'sk-local', 12],
  ])('turns on AI Mode %s', async (_case, typed, sentKey, credentialId) => {
    let listed: Record<string, unknown> = {}
    let saved: unknown
    const created: unknown[] = []
    server.use(
      http.post('/api/ai-mode/models', async ({ request }) => {
        listed = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({ base_url: 'http://gpu:8080/v1', models: ['qwen'] })
      }),
      http.post('/api/credentials', async ({ request }) => {
        created.push(await request.json())
        return HttpResponse.json({ id: 12 }, { status: 201 })
      }),
      http.put('/api/ai-mode/settings', async ({ request }) => {
        saved = await request.json()
        return HttpResponse.json({})
      }),
    )
    renderStep('ai')
    const address = await screen.findByLabelText('Server address')
    await userEvent.clear(address)
    await userEvent.type(address, 'http://gpu:8080/v1')
    if (typed) await userEvent.type(screen.getByLabelText('API key (optional)'), typed)
    await userEvent.click(screen.getByRole('button', { name: 'Check connection' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Turn on AI Mode' }))
    await waitFor(() =>
      expect(saved).toEqual({
        enabled: true,
        llm_base_url: 'http://gpu:8080/v1',
        llm_model: 'qwen',
        llm_credential_id: credentialId,
      }),
    )
    expect(listed.api_key).toBe(sentKey)
    expect(created).toHaveLength(typed ? 1 : 0)
  })

  async function finishWith(ai: object, act?: () => Promise<void>) {
    const sent: Record<string, unknown> = {}
    const record = (name: string) => async ({ request }: { request: Request }) => {
      sent[name] = await request.json()
      return HttpResponse.json({})
    }
    server.use(
      http.get('/api/ai-mode/settings', () => HttpResponse.json({ llm_provider: 'ollama', llm_model: 'qwen', ...ai })),
      http.put('/api/ai-mode/settings', record('settings')),
      http.put('/api/ai-mode/schedule', record('schedule')),
      http.put('/api/system/discovery-settings', record('wizard')),
    )
    renderStep('start')
    await screen.findByLabelText('Loop trigger')
    await act?.()
    await userEvent.click(screen.getByRole('button', { name: /^Finish/ }))
    await waitFor(() => expect(sent.wizard).toEqual({ setup_dismissed: true }))
    return sent
  }

  it('starts the workflow and the loop, with a pause of one hour, when a model is connected', async () => {
    const sent = await finishWith({ enabled: true }, async () => {
      expect(screen.getByRole('button', { name: 'Finish and start' })).toBeInTheDocument()
    })
    expect(sent.schedule).toEqual({ schedule_enabled: true, schedule_interval_seconds: 3600 })
    expect(sent.settings).toBeUndefined()
  })

  it('finishes without touching the agents when no model is connected', async () => {
    const sent = await finishWith({ enabled: false }, async () => {
      expect(screen.getByLabelText('AI workflow')).toBeDisabled()
      expect(screen.getByLabelText('Loop trigger')).not.toBeChecked()
    })
    expect(Object.keys(sent)).toEqual(['wizard'])
  })

  it('leaves the loop off for a paid provider unless it is ticked', async () => {
    const sent = await finishWith({ enabled: true, llm_provider: 'openrouter' }, async () => {
      expect(screen.getByText(/every run costs money/)).toBeInTheDocument()
    })
    expect(sent.schedule).toMatchObject({ schedule_enabled: false })
  })

  it('switches both off when the workflow is unticked', async () => {
    const sent = await finishWith({ enabled: true }, () => userEvent.click(screen.getByLabelText('AI workflow')))
    expect(sent.schedule).toMatchObject({ schedule_enabled: false })
    expect(sent.settings).toEqual({ enabled: false })
  })
})
