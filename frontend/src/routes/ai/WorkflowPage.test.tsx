import { QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { queryClient } from '../../lib/queryClient'
import { server } from '../../test/mswServer'
import type { Agent } from '../../api/aiMode'
import { defaultPositions, phoneOrder, WorkflowPage } from './WorkflowPage'

const agent = (id: number, name: string, enabled = true) => ({
  id, name, display_name: null, role: `${name} role`, system_prompt: '', base_url: '', model_override: '',
  temperature: 0.2, max_iterations: 5, enabled_tools: [], subscribes: [`task.${name}`], publishes: ['result.#'],
  require_approval: 'none', enabled, allow_changes: false,
})
const schedule = {
  schedule_enabled: false, schedule_interval_seconds: 600, schedule_entry_agent: 'discoverer', max_run_minutes: 20,
  max_targets: 25, llm_call_timeout_seconds: 120, last_scheduled_at: null, next_run_at: null,
}

afterEach(() => vi.unstubAllGlobals())
beforeEach(() => {
  queryClient.clear()
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  vi.stubGlobal('DOMMatrixReadOnly', class { m22 = 1 })
})

describe('WorkflowPage', () => {
  it('switches an agent off, starts one alone and edits the loop pause', async () => {
    const patches: unknown[] = []
    const starts: string[] = []
    const schedulePuts: unknown[] = []
    server.use(
      http.get('/api/ai-mode/agents', () => HttpResponse.json([agent(1, 'discoverer'), agent(2, 'reviewer')])),
      http.get('/api/ai-mode/status', () =>
        HttpResponse.json({
          ai_enabled: true, run: null, last_run: null, schedule,
          agents: [
            { name: 'discoverer', display_name: null, enabled: true, state: 'stopped', queued: 0 },
            { name: 'reviewer', display_name: null, enabled: true, state: 'stopped', queued: 0 },
          ],
        }),
      ),
      http.patch('/api/ai-mode/agents/:id/workflow', async ({ request }) => {
        patches.push(await request.json())
        return HttpResponse.json(agent(2, 'reviewer', false))
      }),
      http.post('/api/ai-mode/agents/:id/start', ({ params }) => {
        starts.push(String(params.id))
        return HttpResponse.json({ status: 'started', run_id: 1 }, { status: 202 })
      }),
      http.put('/api/ai-mode/schedule', async ({ request }) => {
        schedulePuts.push(await request.json())
        return HttpResponse.json(schedule)
      }),
    )

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <WorkflowPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await userEvent.click(await screen.findByLabelText('reviewer active'))
    await waitFor(() => expect(patches).toEqual([{ enabled: false }]))

    const runButtons = await screen.findAllByText('Run', { selector: 'button' })
    await userEvent.click(runButtons[1])
    await waitFor(() => expect(starts).toEqual(['2']))

    const pause = await screen.findByLabelText('Pause between runs in seconds')
    await userEvent.clear(pause)
    await userEvent.type(pause, '900')
    await userEvent.tab()
    await waitFor(() => expect(schedulePuts).toEqual([{ schedule_interval_seconds: 900 }]))

    await userEvent.click(screen.getByLabelText('Loop on'))
    await waitFor(() => expect(schedulePuts.at(-1)).toEqual({ schedule_enabled: true }))
  })

  it('says what a working agent does, and on which host', async () => {
    server.use(
      http.get('/api/ai-mode/agents', () => HttpResponse.json([agent(1, 'discoverer')])),
      http.get('/api/ai-mode/status', () =>
        HttpResponse.json({
          ai_enabled: true,
          run: { id: 1, started_by: 'manual', started_at: '2026-01-01T00:00:00Z', deadline_at: '2026-01-01T00:30:00Z', paused: false },
          last_run: null,
          schedule,
          agents: [{ name: 'discoverer', display_name: null, enabled: true, state: 'working', activity: 'tool', doing: { tool: 'run_nmap', request: { target: '10.0.0.9' } }, queued: 0 }],
        }),
      ),
      http.get('/api/ai-mode/messages', () => HttpResponse.json([])),
    )

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <WorkflowPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByText('Checking ports on 10.0.0.9')).toBeInTheDocument()
  })

  it('clicking the node title navigates to the agent edit page, without clicking Active or Run', async () => {
    const starts: string[] = []
    const patches: unknown[] = []
    server.use(
      http.get('/api/ai-mode/agents', () => HttpResponse.json([agent(1, 'discoverer')])),
      http.get('/api/ai-mode/status', () =>
        HttpResponse.json({
          ai_enabled: true, run: null, last_run: null, schedule,
          agents: [{ name: 'discoverer', display_name: null, enabled: true, state: 'stopped', queued: 0 }],
        }),
      ),
      http.patch('/api/ai-mode/agents/:id/workflow', async ({ request }) => {
        patches.push(await request.json())
        return HttpResponse.json(agent(1, 'discoverer', false))
      }),
      http.post('/api/ai-mode/agents/:id/start', ({ params }) => {
        starts.push(String(params.id))
        return HttpResponse.json({ status: 'started', run_id: 1 }, { status: 202 })
      }),
    )

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/ai/workflow']}>
          <Routes>
            <Route path="/ai/workflow" element={<WorkflowPage />} />
            <Route path="/ai/agents/:name/edit" element={<div>EDIT PAGE</div>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await userEvent.click(await screen.findByLabelText('discoverer active'))
    await waitFor(() => expect(patches).toEqual([{ enabled: false }]))
    expect(screen.queryByText('EDIT PAGE')).not.toBeInTheDocument()

    await userEvent.click(await screen.findByText('discoverer role'))
    expect(await screen.findByText('EDIT PAGE')).toBeInTheDocument()
  })

  it('replays the last finished run: who works, what moves and how it ended', async () => {
    const step = (ts: string, name: string, kind: string, tool: string, request: unknown) => ({
      idx: 0, ts, kind, name: tool, agent: name, request, response: {}, duration_ms: 0, prompt_tokens: 0, completion_tokens: 0,
    })
    const run = {
      id: 7, status: 'done', started_at: '2026-01-01T00:00:00Z', finished_at: '2026-01-01T00:08:02Z',
      result: 'Checked 2 devices, found 1 problem.', step_count: 1,
    }
    server.use(
      http.get('/api/ai-mode/agents', () => HttpResponse.json([agent(1, 'discoverer'), agent(2, 'reviewer')])),
      http.get('/api/ai-mode/status', () =>
        HttpResponse.json({
          ai_enabled: true, run: null, last_run: run, schedule,
          agents: [
            { name: 'discoverer', display_name: null, enabled: true, state: 'stopped', queued: 0 },
            { name: 'reviewer', display_name: null, enabled: true, state: 'stopped', queued: 0 },
          ],
        }),
      ),
      http.get('/api/overview/problems', () =>
        HttpResponse.json({
          problems: [], hosts: [], last_checked: null, last_run_seconds: null,
          agents: [{ name: 'discoverer', label: 'discoverer', did: 'Scanned 2 hosts' }],
        }),
      ),
      http.get('/api/ai-mode/runs/7', () =>
        HttpResponse.json({ ...run, steps: [step('2026-01-01T00:00:02Z', 'discoverer', 'tool', 'scan_host', { targets: ['a', 'b'] })] }),
      ),
      http.get('/api/ai-mode/messages', () =>
        HttpResponse.json([
          {
            id: 1, run_id: 7, ts: '2026-01-01T00:00:01Z', topic: 'task.discoverer', sender: 'human', payload: {},
            correlation_id: 'c', reply_to: null, hops: 0, status: 'delivered', note: null,
            deliveries: [{ recipient: 'discoverer', state: 'acked' }],
          },
        ]),
      ),
    )

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <WorkflowPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByText('Scanned 2 hosts')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Replay the last run' }))
    expect(await screen.findByText('Banana gave discoverer a task')).toBeInTheDocument()
    expect(screen.getByText('Replay of run #7')).toBeInTheDocument()
    expect(screen.queryByLabelText('discoverer active')).not.toBeInTheDocument()

    const position = screen.getByLabelText('Position in the replay')
    fireEvent.change(position, { target: { value: position.getAttribute('max') } })
    expect(await screen.findByText('Checked 2 devices, found 1 problem.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Close the replay' }))
    expect(await screen.findByLabelText('discoverer active')).toBeInTheDocument()
  })

  it('plays an invented example when nothing has run, from a link too', async () => {
    const names = ['discoverer', 'bellaco', 'sinverguenza', 'reporter']
    server.use(
      http.get('/api/ai-mode/agents', () => HttpResponse.json(names.map((name, i) => agent(i + 1, name)))),
      http.get('/api/ai-mode/status', () =>
        HttpResponse.json({
          ai_enabled: false, run: null, last_run: null, schedule,
          agents: names.map((name) => ({ name, display_name: null, enabled: true, state: 'stopped', queued: 0 })),
        }),
      ),
    )
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/ai/workflow?example=1']}>
          <WorkflowPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByText('Example run')).toBeInTheDocument()
    expect(screen.getByText(/are invented/)).toBeInTheDocument()
    const position = screen.getByLabelText('Position in the replay')
    fireEvent.change(position, { target: { value: position.getAttribute('max') } })
    expect(await screen.findByText('Checked 8 devices, found 6 problems.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Read its report' })).toHaveAttribute('href', '/reports?example=1')
    await userEvent.click(screen.getByRole('button', { name: 'Close the replay' }))
    expect(await screen.findByRole('button', { name: 'Watch an example' })).toBeInTheDocument()
  })

  it('puts an agent after the last one it hears from, and one nobody talks to below the start', () => {
    const agents = [agent(1, 'a'), agent(2, 'b'), agent(3, 'c'), agent(4, 'alone')] as unknown as Agent[]
    const at = defaultPositions(agents, 'a', [
      { from: 'a', to: 'b' },
      { from: 'a', to: 'c' },
      { from: 'b', to: 'c' },
      { from: 'c', to: 'a' },
    ])
    expect(at.get('a')!.x).toBeLessThan(at.get('b')!.x)
    expect(at.get('b')!.x).toBeLessThan(at.get('c')!.x)
    expect(at.get('alone')!.x).toBe(0)
    expect(at.get('alone')!.y).toBeGreaterThan(0)
  })

  it('stands the agents in one column on a phone, in the order they hear from each other', async () => {
    const names = ['alone', 'reporter', 'bellaco', 'discoverer']
    const edges = [
      { from: 'discoverer', to: 'bellaco' },
      { from: 'discoverer', to: 'reporter' },
      { from: 'bellaco', to: 'reporter' },
    ]
    const agents = names.map((name, i) => agent(i + 1, name))
    expect(phoneOrder(agents as unknown as Agent[], 'discoverer', edges)).toEqual([
      'banana', 'discoverer', 'bellaco', 'reporter', 'alone',
    ])

    vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener() {}, removeEventListener() {} }))
    // A place saved on a wide screen is not used.
    const saved = agents.map((a) => ({ ...a, workflow_x: 900, workflow_y: 900 }))
    server.use(
      http.get('/api/ai-mode/agents', () => HttpResponse.json(saved)),
      http.get('/api/ai-mode/status', () =>
        HttpResponse.json({
          ai_enabled: true, run: null, last_run: null, schedule,
          agents: names.map((name) => ({ name, display_name: null, enabled: true, state: 'stopped', queued: 0 })),
        }),
      ),
    )
    const { container } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <WorkflowPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )
    await screen.findByLabelText('bellaco active')
    const boxes = [...container.querySelectorAll<HTMLElement>('.react-flow__node')]
    expect(boxes).toHaveLength(5)
    expect(boxes.every((box) => box.style.transform.startsWith('translate(0px,'))).toBe(true)
    expect(new Set(boxes.map((box) => box.style.transform)).size).toBe(5)
    expect(screen.queryByText(/Drag the boxes/)).not.toBeInTheDocument()
  })
})
