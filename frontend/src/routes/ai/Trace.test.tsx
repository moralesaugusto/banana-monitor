import { describe, expect, it } from 'vitest'
import type { AiRunStep } from '../../api/aiMode'
import { explainStep } from './Trace'

const step = (request: unknown, response: unknown): AiRunStep => ({
  idx: 0, ts: '', kind: 'tool', name: 'scan_host', request, response, duration_ms: 0, prompt_tokens: 0, completion_tokens: 0,
})

describe('explainStep for scan_host', () => {
  it('says how many services one scan saved', () => {
    expect(explainStep(step({ target: '192.168.1.5' }, { method: 'builtin', open_ports: [22, 80], saved_services: 1 }))).toBe(
      "Scanned 192.168.1.5 with Banana's own probes: 2 open ports. 1 service saved.",
    )
  })

  it('sums up a scan of several hosts, and a dry run', () => {
    expect(explainStep(step({ targets: ['a', 'b'] }, { hosts: [{}, {}], saved_services: 7 }))).toBe('Scanned 2 hosts. 7 services saved.')
    expect(explainStep(step({ targets: ['a'] }, { hosts: [{}], saved_services: 0, dry_run: true }))).toBe(
      'Scanned 1 host. Dry run: nothing saved.',
    )
  })
})
