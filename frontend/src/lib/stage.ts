import type { AiRunStep, BusMessage } from '../api/aiMode'

/** Who starts a run and reads the exact facts: the platform itself, drawn as the first box. */
export const PLATFORM = 'banana'
/** How long a message is shown moving along its arrow. */
export const MOVING_MS = 1_800
const REPLAY_MS = 45_000

export type StageEvent = { at: number } & (
  | { kind: 'step'; agent: string; text: string; tool: boolean }
  | { kind: 'message'; agent: string; to: string[]; id: number }
)

export interface Stage {
  /** Agents in the middle of a job, with what each is doing. */
  doing: Record<string, string>
  toolCalls: Record<string, number>
  moving: { id: number; from: string; to: string }[]
  lastMessage: { from: string; to: string[] } | null
}

const text = (value: unknown) => (typeof value === 'string' ? value : '')

/** One trace step in plain words. */
export function describeStep(step: Pick<AiRunStep, 'kind' | 'name' | 'request'>): string {
  if (step.kind === 'error') return 'Something failed'
  if (step.kind === 'llm') return 'Asking the model what to do next'
  const r = (step.request ?? {}) as Record<string, unknown>
  const host = text(r.host) || text(r.ip) || text(r.target)
  const on = host ? ` on ${host}` : ''
  switch (step.name) {
    case 'host_facts':
      return `Reading the facts of ${host}`
    case 'scan_host':
      return Array.isArray(r.targets) ? `Scanning ${r.targets.length} hosts` : `Scanning ${host || 'a host'}`
    case 'ssh_readonly':
    case 'winrm_readonly':
      return `Running ${text(r.command) || 'a command'}${on}`
    case 'run_nmap':
      return `Checking ports${on}`
    case 'proxmox_get':
      return 'Asking Proxmox'
    case 'http_inspect':
      return 'Opening a web page'
    case 'list_inspect_targets':
      return 'Looking up which hosts it can log in to'
    case 'record_finding':
      return `Writing down a finding${on}`
    case 'save_report':
      return 'Saving the report'
    default:
      return `Using ${(step.name ?? 'a tool').replaceAll('_', ' ')}${on}`
  }
}

/** A run as a list of moments. A step is recorded when it ends, so its start is its duration earlier. */
export function stageEvents(steps: AiRunStep[], messages: BusMessage[]): StageEvent[] {
  return [
    ...steps
      .filter((s) => s.agent)
      .map((s): StageEvent => ({
        at: new Date(s.ts).getTime() - s.duration_ms,
        kind: 'step',
        agent: s.agent as string,
        text: describeStep(s),
        tool: s.kind === 'tool',
      })),
    ...messages
      .filter((m) => !m.topic.startsWith('approval.'))
      .map((m): StageEvent => ({
        at: new Date(m.ts).getTime(),
        kind: 'message',
        agent: m.sender === 'human' ? PLATFORM : m.sender,
        to: m.deliveries.map((d) => d.recipient),
        id: m.id,
      })),
  ].sort((a, b) => a.at - b.at)
}

/** The same moments on a short clock. Long waits shrink more than short ones, so a two minute scan still reads
 * as the longest step without taking two minutes; a message gets the time its dot needs. */
export function replayTimeline(events: StageEvent[]): { events: StageEvent[]; length: number } {
  const weights = events.map((e, i) => {
    const gap = i + 1 < events.length ? Math.sqrt((events[i + 1].at - e.at) / 1000) : 0
    return e.kind === 'message' ? Math.max(gap, 4) : gap
  })
  const total = weights.reduce((sum, w) => sum + w, 0)
  const unit = Math.min(1_000, REPLAY_MS / Math.max(total, 1))
  let at = 0
  const timed = events.map((e, i) => {
    const event = { ...e, at }
    at += weights[i] * unit
    return event
  })
  return { events: timed, length: at + MOVING_MS }
}

/** What the workflow looks like at one moment. An agent works from its first step until it sends its answer. */
export function stageAt(events: StageEvent[], now: number): Stage {
  const stage: Stage = { doing: {}, toolCalls: {}, moving: [], lastMessage: null }
  for (const e of events) {
    if (e.at > now) break
    if (e.kind === 'step') {
      stage.doing[e.agent] = e.text
      if (e.tool) stage.toolCalls[e.agent] = (stage.toolCalls[e.agent] ?? 0) + 1
    } else {
      delete stage.doing[e.agent]
      stage.lastMessage = { from: e.agent, to: e.to }
      if (now - e.at < MOVING_MS) stage.moving.push(...e.to.map((to) => ({ id: e.id, from: e.agent, to })))
    }
  }
  return stage
}

/** The last moment up to `now` at which the picture changed, so nothing is drawn again between two. */
export function lastChange(events: StageEvent[], now: number): number {
  let last = 0
  for (const e of events) {
    for (const at of e.kind === 'message' ? [e.at, e.at + MOVING_MS] : [e.at]) if (at <= now && at > last) last = at
  }
  return last
}

/** The newest message as a sentence. */
export function caption(stage: Stage, label: (agent: string) => string): string {
  if (!stage.lastMessage) return stage.doing[PLATFORM] ? 'Banana reads the hosts it can log in to' : ''
  const { from, to } = stage.lastMessage
  const names = to.map(label)
  const listed = names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0]
  if (from === PLATFORM) return `Banana gave ${listed} a task`
  return listed ? `${label(from)} sent its answer to ${listed}` : `${label(from)} finished`
}
