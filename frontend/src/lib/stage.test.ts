import { describe, expect, it } from 'vitest'
import type { AiRunStep, BusMessage } from '../api/aiMode'
import { caption, describeStep, lastChange, MOVING_MS, replayTimeline, stageAt, stageEvents } from './stage'

const step = (ts: string, agent: string, name: string, request: unknown, duration_ms = 0): AiRunStep => ({
  idx: 0, ts, kind: 'tool', name, agent, request, response: {}, duration_ms, prompt_tokens: 0, completion_tokens: 0,
})
const message = (id: number, ts: string, sender: string, to: string[]): BusMessage => ({
  id, run_id: 1, ts, topic: `result.${sender}`, sender, payload: {}, correlation_id: 'c', reply_to: null, hops: 0,
  status: 'delivered', note: null, deliveries: to.map((recipient) => ({ recipient, state: 'acked' })),
})

const events = stageEvents(
  [
    step('2026-01-01T00:02:10Z', 'discoverer', 'scan_host', { targets: ['10.0.0.1', '10.0.0.2'] }, 120_000),
    step('2026-01-01T00:02:20Z', 'bellaco', 'ssh_readonly', { host: '10.0.0.1', command: 'uptime' }, 1_000),
  ],
  [
    message(1, '2026-01-01T00:00:05Z', 'human', ['discoverer']),
    message(2, '2026-01-01T00:02:12Z', 'discoverer', ['bellaco', 'reporter']),
    message(3, '2026-01-01T00:02:30Z', 'bellaco', []),
  ],
)
const label = (name: string) => name.toUpperCase()

describe('stage', () => {
  it('orders a run by when things started, and follows one agent from its first step to its answer', () => {
    expect(events.map((e) => `${e.kind} ${e.agent}`)).toEqual([
      'message banana', 'step discoverer', 'message discoverer', 'step bellaco', 'message bellaco',
    ])
    const during = stageAt(events, events[1].at)
    expect(during.doing).toEqual({ discoverer: 'Scanning 2 hosts' })
    expect(caption(during, label)).toBe('Banana gave DISCOVERER a task')

    const handover = stageAt(events, events[2].at)
    expect(handover.doing).toEqual({})
    expect(handover.moving.map((m) => `${m.from}>${m.to}`)).toEqual(['discoverer>bellaco', 'discoverer>reporter'])
    expect(caption(handover, label)).toBe('DISCOVERER sent its answer to BELLACO and REPORTER')
    expect(stageAt(events, Infinity)).toMatchObject({ doing: {}, moving: [], toolCalls: { discoverer: 1, bellaco: 1 } })
  })

  it('replays a long run in under a minute, with the longest step still the longest', () => {
    const { events: timed, length } = replayTimeline(events)
    expect(length).toBeLessThan(60_000)
    const gaps = timed.slice(1).map((e, i) => e.at - timed[i].at)
    expect(Math.max(...gaps)).toBe(gaps[1])
  })

  it('changes only when something starts, is sent or arrives', () => {
    const sent = events[2].at
    expect(lastChange(events, sent + 500)).toBe(sent)
    const arrived = lastChange(events, sent + MOVING_MS + 1)
    expect(arrived).toBe(sent + MOVING_MS)
    expect(stageAt(events, arrived).moving).toEqual([])
  })

  it('names the host and says something for a tool it does not know', () => {
    expect(describeStep({ kind: 'tool', name: 'ssh_readonly', request: { host: '10.0.0.1', command: 'last' } })).toBe('Running last on 10.0.0.1')
    expect(describeStep({ kind: 'tool', name: 'virustotal_hash', request: {} })).toBe('Using virustotal hash')
  })
})
