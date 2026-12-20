import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api } from './client'

export type AgentProvider = 'ollama' | 'openrouter'

export interface AiModeSettings {
  enabled: boolean
  system_prompt: string
  model_override: string
  llm_base_url: string
  llm_model: string
  llm_provider: AgentProvider
  llm_credential_id: number | null
  llm_call_timeout_seconds: number
  max_iterations: number
  temperature: number
  max_targets: number
  enabled_tools: string[]
  allow_undefined_network_scan: boolean
  undefined_scan_max_hosts: number
  allow_public_targets: boolean
  cred_allow_unlisted_hosts: boolean
  cred_no_attempt_limit: boolean
  cred_trust_new_host_keys: boolean
  cred_pool_for_updates: boolean
  ollama_max_concurrent_calls: number
  openrouter_max_concurrent_calls: number
  memory_max_entries_per_agent: number
  memory_max_content_chars: number
  memory_max_inject_chars: number
  knowledge_base_enabled: boolean
  knowledge_embedding_base_url: string
  knowledge_embedding_model: string
  knowledge_embedding_credential_id: number | null
  cost_budget_usd: number | null
}

export interface ToolInfo {
  name: string
  description: string
  parameters: Record<string, unknown>
  enabled: boolean
  runs_on: 'local_program' | 'in_process' | 'lan' | 'internet' | 'target_host'
  runs_on_label: string
  where: string
  safeguards: string[]
  agents: { id: number; name: string }[]
}

export interface ToolUsage {
  name: string
  calls: number
  errors: number
  last_used: string
  last_run_id: number
  worked_request: unknown
  worked_response: unknown
  worked_run_id: number | null
  stopped_request: unknown
  stopped_reason: string | null
  stopped_run_id: number | null
}

export interface AiModeTools {
  default_system_prompt: string
  tools: ToolInfo[]
  guardrails: string[]
  allowed_nmap_flags: string
}

export interface ToolAvailability {
  name: string
  kind: 'builtin' | 'command' | 'mcp'
  status: 'ok' | 'missing' | 'unreachable' | 'blocked'
  detail: string
}

export interface AiRunSummary {
  id: number
  started_at: string
  finished_at: string | null
  status: 'running' | 'done' | 'error'
  targets: string[]
  dry_run: boolean
  model: string
  prompt_tokens: number
  completion_tokens: number
  summary: string | null
  error: string | null
  step_count: number
  services_recorded: number
  /** One sentence on how the run ended; null while it is running. */
  result?: string | null
  report_id?: number | null
  paused?: boolean
  started_by?: 'manual' | 'schedule'
  stop_reason?: 'manual' | 'time_limit' | null
  entry_agent?: string
  agents?: string[]
  tools?: string[]
}

export interface AiRunStep {
  idx: number
  ts: string
  kind: 'llm' | 'tool' | 'error'
  name: string | null
  agent?: string | null
  request: unknown
  response: unknown
  duration_ms: number
  prompt_tokens: number
  completion_tokens: number
}

export interface AiRunDetail extends AiRunSummary {
  base_url: string
  system_prompt: string
  settings_snapshot: Record<string, unknown>
  steps: AiRunStep[]
}

export function useAiModeSettings() {
  return useQuery({
    queryKey: ['ai-mode', 'settings'],
    queryFn: () => api.get<AiModeSettings>('/ai-mode/settings'),
  })
}

export function useUpdateAiModeSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Partial<AiModeSettings>) => api.put<AiModeSettings>('/ai-mode/settings', payload),
    onSuccess: (settings) => {
      queryClient.setQueryData(['ai-mode', 'settings'], settings)
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'tools'] })
    },
  })
}

export function useResetAiMode() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<void>('/ai-mode/reset', {}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['ai-mode'] }),
  })
}

export function useAiModeTools() {
  return useQuery({ queryKey: ['ai-mode', 'tools'], queryFn: () => api.get<AiModeTools>('/ai-mode/tools') })
}

export interface PipelineStage {
  id: string
  title: string
  status: 'pass' | 'stop' | 'skip' | 'note'
  detail: string
}

export interface ToolTrace {
  stages: PipelineStage[]
  would_run: boolean
  command: string | null
}

/** Walks a hand-written call through the gates a real call passes. Runs nothing. */
export function useTryToolCall(name: string) {
  return useMutation({
    mutationFn: (payload: { arguments: Record<string, unknown>; agent_id: number | null }) =>
      api.post<ToolTrace>(`/ai-mode/tools/${name}/try`, payload),
  })
}

export function useToolUsage() {
  return useQuery({ queryKey: ['ai-mode', 'tools', 'usage'], queryFn: () => api.get<ToolUsage[]>('/ai-mode/tools/usage') })
}

/** Never fetched on its own: the Tools page's "Check availability" button calls `refetch`, because the
 * check contacts MCP servers. */
export function useToolAvailability() {
  return useQuery({
    queryKey: ['ai-mode', 'tools', 'availability'],
    queryFn: () => api.get<ToolAvailability[]>('/ai-mode/tools/availability'),
    enabled: false,
  })
}

export function useAiRuns() {
  return useQuery({
    queryKey: ['ai-mode', 'runs'],
    queryFn: () => api.get<AiRunSummary[]>('/ai-mode/runs'),
    refetchInterval: (query) => (query.state.data?.some((r) => r.status === 'running') ? 2_000 : 10_000),
  })
}

export function useAiRun(id: number | undefined) {
  return useQuery({
    queryKey: ['ai-mode', 'run', id],
    queryFn: () => api.get<AiRunDetail>(`/ai-mode/runs/${id}`),
    enabled: id !== undefined,
    refetchInterval: (query) => (query.state.data?.status === 'running' ? 1_500 : false),
  })
}

export function useStartAiRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: { targets: string[]; dry_run: boolean; entry_agent?: string; message?: string | null }) =>
      api.post<AiRunSummary>('/ai-mode/runs', payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['ai-mode', 'runs'] }),
  })
}

export interface CustomTool {
  id: number
  name: string
  description: string
  kind: 'command' | 'mcp'
  command: string[]
  mcp_url: string | null
  mcp_tool: string | null
  parameters: Record<string, unknown>
  enabled: boolean
  mcp_server_id?: number | null
}
export type CustomToolInput = Omit<CustomTool, 'id' | 'mcp_server_id'>

export interface Guardrail {
  id: number
  name: string
  description: string
  kind: 'deny_regex' | 'allow_regex'
  pattern: string
  enabled: boolean
  applies_to: 'default' | 'all'
}
export type GuardrailInput = Omit<Guardrail, 'id'>

function useCrud<T extends { id: number }, I>(path: string, key: string) {
  const queryClient = useQueryClient()
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['ai-mode', key] })
    queryClient.invalidateQueries({ queryKey: ['ai-mode', 'settings'] })
  }
  return {
    list: useQuery({ queryKey: ['ai-mode', key], queryFn: () => api.get<T[]>(path) }),
    save: useMutation({
      mutationFn: ({ id, input }: { id?: number; input: I }) =>
        id === undefined ? api.post<T>(path, input) : api.put<T>(`${path}/${id}`, input),
      onSuccess: invalidate,
    }),
    remove: useMutation({ mutationFn: (id: number) => api.delete<void>(`${path}/${id}`), onSuccess: invalidate }),
  }
}

export const useCustomTools = () => useCrud<CustomTool, CustomToolInput>('/ai-mode/custom-tools', 'custom-tools')

export interface ToolTestResult {
  id: number
  name: string
  ok: boolean
  detail: string
  duration_ms: number
  arguments_used: Record<string, unknown>
}

/** Actually calls one custom tool (against loopback) - a real end-to-end check, not a listing check. */
export function useTestCustomTool() {
  return useMutation({
    mutationFn: (id: number) => api.post<ToolTestResult>(`/ai-mode/custom-tools/${id}/test`, {}),
  })
}

/** Actually calls every enabled custom tool. Can take a while (bounded concurrency server-side). */
export function useTestAllCustomTools() {
  return useMutation({
    mutationFn: () => api.post<ToolTestResult[]>('/ai-mode/custom-tools/test-all', {}),
  })
}

// --- MCP servers: test, import every tool, refresh, delete with the tools ----------------

export interface McpServer {
  id: number
  name: string
  url: string
  tool_count: number
}

export interface McpTestResult {
  ok: boolean
  detail: string
  server_name: string
  server_version: string
  tool_count: number
  tool_names: string[]
  duration_ms: number
}

export interface McpImportResult {
  added: number
  updated: number
  removed: number
  unscoped: string[]
}

export const useMcpServers = () =>
  useQuery({ queryKey: ['ai-mode', 'mcp-servers'], queryFn: () => api.get<McpServer[]>('/ai-mode/mcp-servers') })

/** Everything that depends on the tool list: the tools, the servers' counts, and the enabled lists. */
function useRefreshAfterMcpChange() {
  const queryClient = useQueryClient()
  return () => {
    for (const key of ['mcp-servers', 'custom-tools', 'settings', 'agents', 'tools'])
      queryClient.invalidateQueries({ queryKey: ['ai-mode', key] })
  }
}

export function useSaveMcpServer() {
  const refresh = useRefreshAfterMcpChange()
  return useMutation({
    mutationFn: ({ id, input }: { id?: number; input: { name: string; url: string } }) =>
      id === undefined
        ? api.post<McpServer>('/ai-mode/mcp-servers', input)
        : api.put<McpServer>(`/ai-mode/mcp-servers/${id}`, input),
    onSuccess: refresh,
  })
}

export function useTestMcpConnection() {
  return useMutation({
    mutationFn: (url: string) => api.post<McpTestResult>('/ai-mode/mcp-servers/test', { url }),
  })
}

export function useImportMcpTools() {
  const refresh = useRefreshAfterMcpChange()
  return useMutation({
    mutationFn: ({ id, removeMissing }: { id: number; removeMissing: boolean }) =>
      api.post<McpImportResult>(`/ai-mode/mcp-servers/${id}/import`, { remove_missing: removeMissing }),
    onSuccess: refresh,
  })
}

export function useDeleteMcpServer() {
  const refresh = useRefreshAfterMcpChange()
  return useMutation({
    mutationFn: (id: number) => api.delete<{ tools_removed: number }>(`/ai-mode/mcp-servers/${id}`),
    onSuccess: refresh,
  })
}

export const useGuardrails = () => useCrud<Guardrail, GuardrailInput>('/ai-mode/guardrails', 'guardrails')

// --- Multi-agent: agents, the message bus, human-in-the-loop ----------------------

export type ApprovalMode = 'none' | 'messages' | 'tools' | 'both'

export interface Agent {
  id: number
  memory_count?: number
  name: string
  display_name: string | null
  role: string
  system_prompt: string
  base_url: string
  provider: AgentProvider | ''
  credential_id: number | null
  model_override: string
  temperature: number
  max_iterations: number
  llm_timeout_seconds?: number
  max_run_minutes?: number
  enabled_tools: string[]
  mcp_url_override: string | null
  mcp_timeout_seconds: number
  memory_max_entries_override?: number
  memory_max_content_chars_override?: number
  memory_max_inject_chars_override?: number
  subscribes: string[]
  publishes: string[]
  require_approval: ApprovalMode
  enabled: boolean
  allow_changes: boolean
  allow_any_target?: boolean
  max_targets?: number
  credential_scope?: CredentialScope
  credential_scope_ids?: number[]
  workflow_x?: number | null
  workflow_y?: number | null
  fallback_provider?: AgentProvider | ''
  fallback_base_url?: string
  fallback_model?: string
  fallback_credential_id?: number | null
}
export type CredentialScope = 'bound' | 'pool' | 'selected'
export type AgentInput = Omit<Agent, 'id'>

/** The label to show a human; `name` is the stable identifier other settings (schedule, manual run) refer to. */
export function agentLabel(agent: { name: string; display_name?: string | null }): string {
  return agent.display_name || agent.name
}

export const useAgents = () => useCrud<Agent, AgentInput>('/ai-mode/agents', 'agents')

export interface MemoryEntry {
  id: number
  content: string
  created_at: string
}

/** An agent's saved `remember` notes: viewable and prunable by a human, see internal notes. */
export function useAgentMemory(agentId: number | undefined) {
  const queryClient = useQueryClient()
  const path = `/ai-mode/agents/${agentId}/memory`
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['ai-mode', 'agent-memory', agentId] })
  return {
    list: useQuery({
      queryKey: ['ai-mode', 'agent-memory', agentId],
      queryFn: () => api.get<MemoryEntry[]>(path),
      enabled: agentId !== undefined,
    }),
    removeOne: useMutation({
      mutationFn: (memoryId: number) => api.delete<void>(`${path}/${memoryId}`),
      onSuccess: invalidate,
    }),
    clearAll: useMutation({ mutationFn: () => api.delete<void>(path), onSuccess: invalidate }),
  }
}

/** Wipes every agent's saved `remember` notes at once - "clean all memory", not scoped to one agent. */
export function useClearAllAgentMemory() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api.delete<void>('/ai-mode/memory'),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'agents'] })
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'agent-memory'] })
    },
  })
}

export type VerifyStatus = 'ok' | 'info' | 'warn' | 'fail'
export interface VerifyCheck {
  id: string
  status: VerifyStatus
  title: string
  detail: string
}
export interface VerifyResult {
  ok: boolean
  checks: VerifyCheck[]
}

/** Pre-flight checks of an agent's settings (saved or not): tools, Ollama host and model, readers, prerequisites. */
export function useVerifyAgent() {
  return useMutation({
    mutationFn: ({ input, agentId }: { input: AgentInput; agentId?: number }) =>
      api.post<VerifyResult>(`/ai-mode/agents/verify${agentId === undefined ? '' : `?agent_id=${agentId}`}`, input),
  })
}

export interface AgentConnectionTestInput {
  provider?: string
  base_url?: string
  model?: string
  credential_id?: number | null
  api_key?: string
  timeout_seconds?: number
}

/** Just the live-connection part of Verify (host/key/model/reply/tool-calling) - same shape and
 * same checks as the chat assistant's and the agents' default LLM's own "Test connection". */
export function useTestAgentConnection() {
  return useMutation({
    mutationFn: (input: AgentConnectionTestInput) =>
      api.post<VerifyResult>('/ai-mode/agents/test-connection', input),
  })
}

export interface BusMessage {
  id: number
  run_id: number
  ts: string
  topic: string
  sender: string
  payload: { text?: string; [key: string]: unknown }
  correlation_id: string
  reply_to: string | null
  hops: number
  status: 'delivered' | 'held' | 'rejected' | 'approved'
  note: string | null
  deliveries: { recipient: string; state: 'pending' | 'delivered' | 'acked' | 'rejected' | 'dropped' }[]
}

export function useMessages(runId: number | undefined, filter: { topic?: string; allRuns?: boolean } = {}) {
  const { topic, allRuns = false } = filter
  return useQuery({
    queryKey: ['ai-mode', 'messages', runId, topic, allRuns],
    queryFn: () => {
      const params = new URLSearchParams()
      if (!allRuns) params.set('run_id', String(runId))
      if (topic) params.set('topic', topic)
      return api.get<BusMessage[]>(`/ai-mode/messages?${params}`)
    },
    enabled: runId !== undefined || allRuns,
    refetchInterval: 3_000,
  })
}

/** Server-sent events tell us something happened on the bus; we refetch the log, which stays the source of truth. */
export function useBusEvents() {
  const queryClient = useQueryClient()
  useEffect(() => {
    if (typeof EventSource === 'undefined') return
    const source = new EventSource('/api/ai-mode/events')
    source.onmessage = () => {
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'messages'] })
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'runs'] })
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'status'] })
    }
    return () => source.close()
  }, [queryClient])
}

export function useMessageActions() {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['ai-mode', 'messages'] })
  return {
    approve: useMutation({
      mutationFn: ({ id, payload }: { id: number; payload?: Record<string, unknown> }) =>
        api.post(`/ai-mode/messages/${id}/approve`, { payload: payload ?? null }),
      onSuccess: refresh,
    }),
    reject: useMutation({
      mutationFn: ({ id, reason }: { id: number; reason: string }) =>
        api.post(`/ai-mode/messages/${id}/reject`, { reason }),
      onSuccess: refresh,
    }),
    send: useMutation({
      mutationFn: (body: { run_id: number; topic: string; text: string; correlation_id?: string }) =>
        api.post<BusMessage>('/ai-mode/messages', body),
      onSuccess: refresh,
    }),
  }
}

export function useRunControl() {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['ai-mode', 'runs'] })
  const useAction = (action: 'pause' | 'resume' | 'stop') =>
    useMutation({ mutationFn: (runId: number) => api.post(`/ai-mode/runs/${runId}/${action}`, {}), onSuccess: refresh })
  return { pause: useAction('pause'), resume: useAction('resume'), stop: useAction('stop') }
}

/** Asks a host which models it serves; an empty host means the agents' default. A typed key is never stored. */
export function useListModels() {
  return useMutation({
    mutationFn: (input: { base_url: string; provider: string; credential_id?: number | null; api_key?: string }) =>
      api.post<{ base_url: string; models: string[] }>('/ai-mode/models', input),
  })
}

// --- Schedule, time limits and live agent status ------------------------------------

export interface Schedule {
  schedule_enabled: boolean
  schedule_interval_seconds: number
  schedule_entry_agent: string
  max_run_minutes: number
  max_targets: number
  llm_call_timeout_seconds: number
  last_scheduled_at: string | null
  next_run_at: string | null
}

export type AgentStateName = 'working' | 'waiting' | 'paused' | 'scheduled' | 'stopped' | 'disabled'
export type AgentActivity = 'llm' | 'tool' | 'held' | null

export interface AiStatus {
  ai_enabled: boolean
  run: { id: number; started_by: 'manual' | 'schedule'; started_at: string; deadline_at: string; paused: boolean } | null
  last_run: AiRunSummary | null
  agents: {
    name: string
    display_name: string | null
    enabled: boolean
    state: AgentStateName
    activity: AgentActivity
    /** The tool call it is waiting for. */
    doing?: { tool: string; request: Record<string, unknown> } | null
    queued: number
  }[]
  schedule: Schedule
}

export function useAiStatus() {
  return useQuery({
    queryKey: ['ai-mode', 'status'],
    queryFn: () => api.get<AiStatus>('/ai-mode/status'),
    refetchInterval: 3_000,
  })
}

export function useUpdateSchedule() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Partial<Omit<Schedule, 'last_scheduled_at' | 'next_run_at'>>) =>
      api.put<Schedule>('/ai-mode/schedule', payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['ai-mode'] }),
  })
}

/** Start or stop one agent. Idle: Start begins a run with that agent first. During a run: Stop removes only that
 * agent, Start brings a stopped one back. */
export function useAgentControl() {
  const queryClient = useQueryClient()
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['ai-mode'] })
  }
  return {
    start: useMutation({
      mutationFn: ({
        agentId,
        targets = [],
        message = null,
      }: { agentId: number; targets?: string[]; message?: string | null }) =>
        api.post<{ status: string; run_id: number }>(`/ai-mode/agents/${agentId}/start`, { targets, message }),
      onSuccess: refresh,
    }),
    stop: useMutation({
      mutationFn: (agentId: number) => api.post<{ status: string }>(`/ai-mode/agents/${agentId}/stop`, {}),
      onSuccess: refresh,
    }),
  }
}

/** Canvas edits: move a node, or switch an agent on or off, without resending its whole configuration. */
export function useUpdateAgentWorkflow() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...patch }: { id: number; enabled?: boolean; workflow_x?: number; workflow_y?: number }) =>
      api.patch<Agent>(`/ai-mode/agents/${id}/workflow`, patch),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'agents'] })
      queryClient.invalidateQueries({ queryKey: ['ai-mode', 'status'] })
    },
  })
}

// --- Bus visibility ---------------------------------------------------------------

export interface BusParty {
  agent: string
  enabled: boolean
  pattern: string
}
export interface BusRoute {
  topic: string
  valid: boolean
  subscribers: BusParty[]
  publishers: BusParty[]
}
export interface BusTopicStats {
  topic: string
  messages: number
  held: number
  last_ts: string
  publishers: string[]
  recipients: string[]
  deliveries: Record<string, number>
}
export interface BusOverview {
  run_id: number | null
  total_messages: number
  topics: BusTopicStats[]
}

/** The server's own answer to "who would receive a message on this topic", from the matcher the bus uses. */
export function useBusRoute(topic: string) {
  return useQuery({
    queryKey: ['ai-mode', 'bus-route', topic],
    queryFn: () => api.get<BusRoute>(`/ai-mode/bus/route?topic=${encodeURIComponent(topic)}`),
    enabled: topic.trim() !== '',
  })
}

/** Per-topic traffic for one run, or for every run when `runId` is null. */
export function useBusOverview(runId: number | null) {
  return useQuery({
    queryKey: ['ai-mode', 'bus-overview', runId],
    queryFn: () => api.get<BusOverview>(`/ai-mode/bus/overview${runId === null ? '' : `?run_id=${runId}`}`),
    placeholderData: keepPreviousData,
    refetchInterval: 5_000,
  })
}

export interface BusGauge {
  used: number
  limit: number | null
}
export interface BusHealth {
  run_id: number
  active: boolean
  messages: BusGauge
  hops: BusGauge
  seconds: BusGauge
  approval_timeout_seconds: number
  agents: { name: string; queued: number; working: boolean; held: number; dropped: number }[]
  held: { message_id: number; topic: string; sender: string; ts: string; age_seconds: number; overdue: boolean }[]
  problems: {
    kind: 'dropped' | 'rejected'
    message_id: number
    topic: string
    sender: string
    recipient: string | null
    reason: string
    ts: string
  }[]
}

/** How close a run is to its limits, and what is stuck or was discarded. */
export function useBusHealth(runId: number | undefined) {
  return useQuery({
    queryKey: ['ai-mode', 'bus-health', runId],
    queryFn: () => api.get<BusHealth>(`/ai-mode/bus/health?run_id=${runId}`),
    enabled: runId !== undefined,
    placeholderData: keepPreviousData,
    refetchInterval: 3_000,
  })
}
