import type { AiRunStep, BusMessage } from '../api/aiMode'

/** An invented run on the network of the example report, for someone who has no model or no run yet. */
const START = Date.UTC(2026, 11, 16, 2, 10)
const at = (second: number) => new Date(START + second * 1000).toISOString()

const HOSTS = [1, 5, 10, 12, 20, 31, 40, 50].map((n) => `192.168.50.${n}`)
const [, PVE, NAS, DNS, MEDIA, WEB] = HOSTS

type Row = [agent: string, from: number, to: number, tool: string | null, request?: Record<string, unknown>]

const ROWS: Row[] = [
  ['banana', 0, 4, 'host_facts', { ip: PVE }],
  ['banana', 4, 7, 'host_facts', { ip: NAS }],
  ['banana', 7, 10, 'host_facts', { ip: DNS }],
  ['banana', 10, 13, 'host_facts', { ip: MEDIA }],
  ['banana', 13, 18, 'host_facts', { ip: WEB }],
  ['discoverer', 20, 28, null],
  ['discoverer', 28, 142, 'scan_host', { targets: HOSTS }],
  ['discoverer', 142, 158, null],
  ['bellaco', 160, 172, null],
  ['bellaco', 172, 176, 'ssh_readonly', { host: NAS, command: 'df -h' }],
  ['bellaco', 176, 190, null],
  ['bellaco', 190, 191, 'record_finding', { ip: NAS }],
  ['bellaco', 206, 210, 'ssh_readonly', { host: PVE, command: 'apt list --upgradable' }],
  ['bellaco', 224, 225, 'record_finding', { ip: PVE }],
  ['bellaco', 240, 246, 'run_nmap', { target: WEB }],
  ['bellaco', 262, 263, 'record_finding', { ip: WEB }],
  ['bellaco', 264, 284, null],
  ['sinverguenza', 162, 180, null],
  ['sinverguenza', 180, 181, 'list_inspect_targets'],
  ['sinverguenza', 200, 206, 'ssh_readonly', { host: WEB, command: 'journalctl -u sshd --since -24h' }],
  ['sinverguenza', 206, 232, null],
  ['sinverguenza', 232, 235, 'ssh_readonly', { host: WEB, command: 'last -n 20' }],
  ['sinverguenza', 254, 255, 'record_finding', { ip: WEB }],
  ['sinverguenza', 256, 318, null],
  ['reporter', 326, 372, null],
  ['reporter', 372, 373, 'save_report'],
  ['reporter', 373, 384, null],
]

const steps: AiRunStep[] = ROWS.map(([agent, from, to, tool, request], idx) => ({
  idx,
  ts: at(to),
  kind: tool ? 'tool' : 'llm',
  name: tool,
  agent,
  request: request ?? {},
  response: {},
  duration_ms: (to - from) * 1000,
  prompt_tokens: 0,
  completion_tokens: 0,
}))

const message = (id: number, second: number, sender: string, topic: string, to: string[]): BusMessage => ({
  id,
  run_id: 0,
  ts: at(second),
  topic,
  sender,
  payload: {},
  correlation_id: 'example',
  reply_to: null,
  hops: 0,
  status: 'delivered',
  note: null,
  deliveries: to.map((recipient) => ({ recipient, state: 'acked' })),
})

export const EXAMPLE_RUN = {
  started_at: at(0),
  finished_at: at(386),
  result: 'Checked 8 devices, found 7 problems.',
  steps,
  messages: [
    message(1, 19, 'human', 'task.discoverer', ['discoverer']),
    message(2, 159, 'discoverer', 'result.discoverer', ['bellaco', 'sinverguenza', 'reporter']),
    message(3, 285, 'bellaco', 'result.bellaco', ['reporter']),
    message(4, 319, 'sinverguenza', 'result.sinverguenza', ['reporter']),
    message(5, 385, 'reporter', 'result.reporter', []),
  ],
}
