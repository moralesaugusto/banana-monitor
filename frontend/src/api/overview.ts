import { useQuery } from '@tanstack/react-query'
import { api } from './client'
import type { AlertStateRow } from './alerts'
import type { EventRow } from './events'

export interface StatusCounts {
  up: number
  down: number
  degraded: number
  unknown: number
}

export interface Attention {
  services_to_review: number
  approvals: number
  failed_run_id: number | null
  alerts_missing: boolean
}

export interface OverviewSummary {
  /** Missing while a newly built page is served by a backend that was not restarted yet. */
  attention?: Attention
  devices: StatusCounts
  services: StatusCounts
  integrations_ok: number
  integrations_error: number
  firing_alerts: AlertStateRow[]
  recent_events: EventRow[]
}

export function useOverview() {
  return useQuery({
    queryKey: ['overview'],
    queryFn: () => api.get<OverviewSummary>('/overview'),
    refetchInterval: 5_000,
  })
}

export interface HealthBucket {
  hour: string
  devices: number | null
  services: number | null
}

/** Per hour over the last day: the share of checks that succeeded (0 to 1), null when nothing was checked. */
export function useHealthTrend() {
  return useQuery({
    queryKey: ['overview', 'health-trend'],
    queryFn: () => api.get<{ buckets: HealthBucket[] }>('/overview/health-trend'),
    refetchInterval: 60_000,
  })
}

export type ProblemLevel = 'urgent' | 'soon' | 'later'

export interface Problem {
  key: string
  level: ProblemLevel
  title: string
  why: string
  fix: string
  found_by: string[]
  evidence: { host: string; ip: string | null; device_id: number | null; proof: string; run_id: number | null }[]
}

export interface HostState {
  device_id: number
  name: string
  ip: string | null
  state: 'down' | ProblemLevel | 'ok' | 'outside' | 'not_assessed'
  label: string
}

export interface OverviewProblems {
  problems: Problem[]
  hosts: HostState[]
  agents: { name: string; label: string; did: string }[]
  last_checked: string | null
  last_run_seconds: number | null
}

/** What is wrong now in plain words, with the evidence, and what the agents did in their last run. */
export function useOverviewProblems() {
  return useQuery({
    queryKey: ['overview', 'problems'],
    queryFn: () => api.get<OverviewProblems>('/overview/problems'),
    refetchInterval: 15_000,
  })
}
