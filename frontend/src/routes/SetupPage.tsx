import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  useAiModeSettings,
  useAiStatus,
  useListModels,
  useUpdateAiModeSettings,
  useUpdateSchedule,
  type AiModeSettings,
} from '../api/aiMode'
import { useAlertRules, useCreateAlertRule, type AlertRuleCreate } from '../api/alerts'
import { useAssistantConfig, useUpdateAssistantConfig, type AssistantConfigUpdate } from '../api/assistant'
import { useCreateCredential } from '../api/credentials'
import { useDevices } from '../api/devices'
import {
  defaultAcceptPayload,
  useAcceptService,
  useDiscoveredCandidates,
  type ServiceCandidateAttrs,
} from '../api/discovery'
import { useCreateIntegration, useIntegrations, useIntegrationTypes } from '../api/integrations'
import { useCreateNetwork, useNetworks, useNetworkSuggestions, useScanStatus } from '../api/networks'
import { useApproveSshHostKey, useSshHostKeys } from '../api/sshHostKeys'
import { useDiscoverySettings, useScanAll, useScanOverview, useUpdateDiscoverySettings } from '../api/system'
import type { Network } from '../api/types'
import { Badge } from '../components/Badge'
import { Card } from '../components/Card'
import { PageHeader } from '../components/PageHeader'
import { SchemaFieldsForm } from '../components/SchemaForm'
import { TelegramCard } from '../components/TelegramCard'
import { credentialTypeFor } from '../lib/credentialTypes'
import { formatPause } from '../lib/format'
import { defaultValuesForSchema, parseObjectSchema, schemaValuesComplete } from '../lib/schemaForm'
import { useDoneSteps } from '../lib/setupSteps'

const inputClasses =
  'mt-1 rounded-control border border-line bg-surface px-2 py-1 text-sm text-fg focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent'
const primaryButtonClasses =
  'rounded-control bg-accent px-3 py-1.5 text-sm font-medium text-on-accent transition-colors hover:brightness-95 disabled:opacity-50'
const secondaryButtonClasses =
  'rounded-control border border-line bg-surface px-3 py-1.5 text-sm font-medium text-fg hover:bg-fg-subtle/10 disabled:opacity-50'

function StepCard({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <Card className="p-5">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mt-1 max-w-3xl text-sm text-fg-muted">{text}</p>
      <div className="mt-4 flex flex-col gap-4">{children}</div>
    </Card>
  )
}

function ErrorText({ error }: { error: Error | null }) {
  return error ? <p className="text-sm text-red-600 dark:text-red-400">{error.message}</p> : null
}

function NetworkStep() {
  const { data: networks } = useNetworks()
  const { data: suggestions } = useNetworkSuggestions()
  const create = useCreateNetwork()
  const [cidr, setCidr] = useState('')
  const fresh = (suggestions ?? []).filter((s) => !networks?.some((n) => n.cidr === s.cidr))

  return (
    <StepCard title="Which network should Banana watch?" text="Banana scans these address ranges to find your devices.">
      {networks && networks.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm">
          {networks.map((n) => (
            <li key={n.id} className="flex items-center gap-2">
              <Badge tone="ok">Added</Badge> {n.name} <span className="font-mono text-fg-muted">{n.cidr}</span>
            </li>
          ))}
        </ul>
      )}
      {networks &&
        fresh.map((s) => (
          <div key={s.cidr} className="flex flex-wrap items-center gap-3 text-sm">
            <span>
              This server is on <span className="font-mono">{s.cidr}</span>{' '}
              <span className="text-fg-muted">({s.interface})</span>
            </span>
            <button
              type="button"
              className={primaryButtonClasses}
              disabled={create.isPending}
              onClick={() => create.mutate({ name: networks.length === 0 ? 'Home' : s.interface, cidr: s.cidr })}
            >
              Use {s.cidr}
            </button>
          </div>
        ))}
      <form
        className="flex items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          create.mutate({ name: cidr, cidr }, { onSuccess: () => setCidr('') })
        }}
      >
        <label className="flex flex-col text-sm">
          Another range
          <input className={inputClasses} placeholder="10.0.0.0/24" value={cidr} onChange={(e) => setCidr(e.target.value)} />
        </label>
        <button type="submit" className={secondaryButtonClasses} disabled={!cidr || create.isPending}>
          Add
        </button>
      </form>
      <ErrorText error={create.error} />
    </StepCard>
  )
}

/** Integration types discovery can try a stored credential for. */
const WALLET_TYPES = ['generic_ssh', 'windows_winrm', 'proxmox', 'adguard_home', 'homebridge', 'omada']

function CredentialsStep() {
  const { data: types } = useIntegrationTypes()
  const { data: integrations } = useIntegrations()
  const createCredential = useCreateCredential()
  const createIntegration = useCreateIntegration()
  const [typeKey, setTypeKey] = useState('generic_ssh')
  const [edits, setEdits] = useState<Record<string, unknown>>({})

  const type = types?.find((t) => t.type_key === typeKey)
  const schema = parseObjectSchema(type?.credential_schema)
  const values = schema ? { ...defaultValuesForSchema(schema), ...edits } : edits
  const complete =
    schema !== null &&
    schemaValuesComplete(schema, values) &&
    (typeKey !== 'generic_ssh' || Boolean(values.private_key || values.password))
  const saved = (integrations ?? []).filter((i) => i.credential_id !== null && !i.config.host)

  async function save() {
    if (!type) return
    const label = `${type.display_name} ${values.username ?? 'credential'}`
    const credential = await createCredential.mutateAsync({
      label,
      credential_type: credentialTypeFor(typeKey, values),
      secret: values,
    })
    // No host: this makes it a wallet entry, which a scan tries on matching hosts.
    await createIntegration.mutateAsync({ integration_type: typeKey, name: label, config: {}, credential_id: credential.id })
    setEdits({})
  }

  return (
    <StepCard
      title="How can Banana log in?"
      text="With a login, Banana also reads CPU, memory and disk. Without one it still checks that devices and services respond."
    >
      <p className="rounded-control border border-amber-500/40 p-3 text-sm">
        The next scan tries each login on every matching host it finds. Use a limited, read-only account, not root or an
        administrator. Logins are stored encrypted.
      </p>
      {saved.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm">
          {saved.map((i) => (
            <li key={i.id} className="flex items-center gap-2">
              <Badge tone="ok">Saved</Badge> {i.name}
            </li>
          ))}
        </ul>
      )}
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          save().catch(() => {}) // shown below from the mutations
        }}
      >
        <label className="flex max-w-xs flex-col text-sm">
          Type
          <select
            className={inputClasses}
            value={typeKey}
            onChange={(e) => {
              setTypeKey(e.target.value)
              setEdits({})
            }}
          >
            {types
              ?.filter((t) => WALLET_TYPES.includes(t.type_key))
              .map((t) => (
                <option key={t.type_key} value={t.type_key}>
                  {t.display_name}
                </option>
              ))}
          </select>
        </label>
        {schema && <SchemaFieldsForm parsed={schema} values={values} onChange={setEdits} idPrefix="setup-credential" />}
        <button
          type="submit"
          className={`${secondaryButtonClasses} self-start`}
          disabled={!complete || createCredential.isPending || createIntegration.isPending}
        >
          Save login
        </button>
      </form>
      <ErrorText error={createCredential.error ?? createIntegration.error} />
    </StepCard>
  )
}

function ScanRow({ network }: { network: Network }) {
  const { data: status } = useScanStatus(network.id)
  const scanning = status?.status === 'scanning'
  const text = !status
    ? ''
    : status.error
      ? status.error
      : scanning
        ? `${status.scanned_hosts} of ${status.total_hosts} addresses checked`
        : status.finished_at
          ? `Finished ${new Date(status.finished_at).toLocaleTimeString()}`
          : 'Not scanned yet'
  return (
    <div className="text-sm">
      <div className="flex justify-between gap-3">
        <span>
          {network.name} <span className="font-mono text-fg-muted">{network.cidr}</span>
        </span>
        <span className="text-fg-muted">{text}</span>
      </div>
      {scanning && (
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-fg-subtle/20">
          <div className="h-full bg-accent" style={{ width: `${(status.scanned_hosts / status.total_hosts) * 100}%` }} />
        </div>
      )}
    </div>
  )
}

/**
 * Starts a scan of every network, and refreshes what a scan can change while one runs and once it ends.
 * The wizard trusts SSH host keys on first use, so a new installation can log in to its hosts in the
 * first scan: it turns approval off and approves keys still waiting from an earlier scan.
 */
function ScanButton({ label }: { label: string }) {
  const queryClient = useQueryClient()
  const scanAll = useScanAll()
  const { data: discovery } = useDiscoverySettings()
  const updateDiscovery = useUpdateDiscoverySettings()
  const { data: hostKeys } = useSshHostKeys()
  const approve = useApproveSshHostKey()
  const { data: overview } = useScanOverview()
  const { data: networks } = useNetworks()
  const scanning = overview?.scanning ?? false
  const scanned = overview?.scanned_hosts

  useEffect(() => {
    for (const key of ['devices', 'services', 'discovery', 'integrations', 'ssh-host-keys']) {
      void queryClient.invalidateQueries({ queryKey: [key] })
    }
  }, [queryClient, scanning, scanned])

  async function scan() {
    if (discovery?.ssh_hostkey_approval !== false) await updateDiscovery.mutateAsync({ ssh_hostkey_approval: false })
    for (const key of hostKeys ?? []) if (!key.approved) await approve.mutateAsync(key.id)
    await scanAll.mutateAsync()
    await queryClient.invalidateQueries({ queryKey: ['networks'] })
  }

  return (
    <div>
      <button
        type="button"
        className={primaryButtonClasses}
        disabled={scanning || scanAll.isPending || updateDiscovery.isPending || approve.isPending || !networks?.length}
        onClick={() => scan().catch(() => {}) /* shown below from the mutations */}
      >
        {scanning ? 'Scanning…' : label}
      </button>
      <ErrorText error={updateDiscovery.error ?? approve.error ?? scanAll.error} />
    </div>
  )
}

function ScanStep() {
  const { data: networks } = useNetworks()
  const { data: devices } = useDevices()
  const { data: discovery } = useDiscoverySettings()
  const found = devices?.filter((d) => d.network_id !== null).length ?? 0
  return (
    <StepCard
      title="Find your devices"
      text="Checks every address in your networks. It can take a few minutes, and it keeps running if you move on."
    >
      {networks?.length === 0 && <p className="text-sm text-fg-muted">Add a network first.</p>}
      {networks?.map((n) => (
        <ScanRow key={n.id} network={n} />
      ))}
      <ScanButton label="Scan now" />
      <p className="text-sm">
        {found} {found === 1 ? 'device' : 'devices'} found so far.
      </p>
      <p className="text-sm text-fg-muted">
        Banana trusts the SSH key of each host the first time it sees it, so it can log in right away. To approve every new
        key yourself instead, turn on SSH host key approval in Settings &gt; General.
      </p>
      {discovery?.nmap_installed === false && (
        <p className="rounded-control border border-line bg-canvas p-3 text-sm">
          Tip: install nmap for better detection. Banana finds devices and open ports without it, but nmap names
          more of the services it finds. Install it with <span className="font-mono">sudo apt install nmap</span>,
          then scan again.
        </p>
      )}
    </StepCard>
  )
}

function ReviewStep() {
  const { data: candidates } = useDiscoveredCandidates()
  const { data: discovery } = useDiscoverySettings()
  const accept = useAcceptService()
  const [picks, setPicks] = useState<Record<number, boolean>>({})
  const [accepting, setAccepting] = useState(false)

  const rows = (candidates ?? []).map((candidate) => {
    const attrs = candidate.raw_attributes as ServiceCandidateAttrs
    // The regular check counts only 2xx and 3xx as up, so anything else would start out as an alert.
    const status = Number(attrs.http?.status_code)
    return { candidate, attrs, picked: picks[candidate.id] ?? (status >= 200 && status < 400) }
  })
  const picked = rows.filter((r) => r.picked)

  async function monitorPicked() {
    setAccepting(true)
    try {
      for (const row of picked) await accept.mutateAsync(defaultAcceptPayload(row.candidate))
    } catch {
      // shown below from the mutation
    } finally {
      setAccepting(false)
    }
  }

  return (
    <>
      <StepCard
        title="Choose what to monitor"
        text={
          discovery?.auto_accept_services
            ? 'Devices are listed on the Devices page, and services that answer normally are monitored as soon as they are found. Listed here are the ones that need your choice, such as web pages that answered with an error. The rest stay on the Discovery page.'
            : 'Devices are already listed on the Devices page. Pick the services to check regularly; web pages that answered normally are ticked for you. The rest stay on the Discovery page.'
        }
      >
        {candidates?.length === 0 && <p className="text-sm text-fg-muted">No services are waiting for your choice.</p>}
        {rows.length > 0 && (
          <div className="max-h-96 overflow-y-auto rounded-control border border-line">
            {rows.map(({ candidate, attrs, picked: checked }) => (
              <label key={candidate.id} className="flex items-center gap-3 border-b border-line px-3 py-2 text-sm last:border-b-0">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(e) => setPicks({ ...picks, [candidate.id]: e.target.checked })}
                />
                <span className="font-mono">
                  {attrs.ip}:{attrs.port}
                </span>
                <span className="truncate text-fg-muted">
                  {attrs.http?.title || attrs.nmap_service?.product || attrs.banner || attrs.protocol}
                </span>
              </label>
            ))}
          </div>
        )}
        {rows.length > 0 && (
          <button
            type="button"
            className={`${primaryButtonClasses} self-start`}
            disabled={accepting || picked.length === 0}
            onClick={monitorPicked}
          >
            {accepting ? 'Adding…' : `Monitor ${picked.length} selected`}
          </button>
        )}
        <ErrorText error={accept.error} />
      </StepCard>
    </>
  )
}

const STARTER_RULES: { rule: AlertRuleCreate; text: string; preselected: boolean }[] = [
  {
    rule: {
      name: 'Service down',
      condition_type: 'service_down',
      parameters: { staleness_seconds: 90, for_duration_seconds: 60 },
      severity: 'critical',
    },
    text: 'A service you monitor stops responding.',
    preselected: true,
  },
  {
    rule: {
      name: 'Integration failing',
      condition_type: 'integration_failing',
      parameters: { for_duration_seconds: 120 },
      severity: 'warning',
    },
    text: 'A host Banana logs in to stops answering or rejects the login.',
    preselected: true,
  },
  {
    rule: {
      name: 'Disk almost full',
      condition_type: 'disk_usage_high',
      parameters: { threshold: 90, for_duration_seconds: 60 },
      severity: 'warning',
    },
    text: 'A disk passes 90%.',
    preselected: true,
  },
  {
    rule: {
      name: 'Device unreachable',
      condition_type: 'device_down',
      parameters: { staleness_seconds: 180, for_duration_seconds: 120 },
      severity: 'warning',
    },
    text: 'Any device stops responding. Includes phones and laptops that sleep or leave, so it can be noisy.',
    preselected: false,
  },
]

function AlertsStep() {
  const [, setParams] = useSearchParams()
  const { data: rules } = useAlertRules()
  const create = useCreateAlertRule()
  const [picks, setPicks] = useState<Record<string, boolean>>({})
  const rows = STARTER_RULES.map((starter) => {
    const type = starter.rule.condition_type
    return {
      ...starter,
      type,
      exists: rules?.some((r) => r.condition_type === type) ?? false,
      picked: picks[type] ?? starter.preselected,
    }
  })
  const toCreate = rows.filter((r) => r.picked && !r.exists)

  async function save() {
    for (const row of toCreate) await create.mutateAsync(row.rule)
  }

  return (
    <>
      <StepCard title="When should Banana alert you?" text="A new installation has no alert rules. You can change these on the Alerts page.">
        {rules &&
          rows.map((row) => (
            <label key={row.type} className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                className="mt-1"
                checked={row.exists || row.picked}
                disabled={row.exists}
                onChange={(e) => setPicks({ ...picks, [row.type]: e.target.checked })}
              />
              <span>
                <span className="font-medium">{row.rule.name}</span> {row.exists && <Badge tone="ok">Already set</Badge>}
                <span className="block text-fg-muted">{row.text}</span>
              </span>
            </label>
          ))}
        {rules && toCreate.length > 0 && (
          <button
            type="button"
            className={`${primaryButtonClasses} self-start`}
            disabled={create.isPending}
            onClick={() => save().catch(() => {}) /* shown below from the mutation */}
          >
            Add {toCreate.length} {toCreate.length === 1 ? 'rule' : 'rules'}
          </button>
        )}
        <ErrorText error={create.error} />
        <button
          type="button"
          className="self-start text-sm font-medium text-accent-strong hover:underline"
          onClick={() => setParams({ step: 'ai' })}
        >
          Skip this step
        </button>
      </StepCard>
      <div className="mt-4">
        <TelegramCard />
      </div>
    </>
  )
}

/** The chat assistant has its own connection; this points it at the agents' model so the chat works too. */
function assistantFromAgents(settings: AiModeSettings): AssistantConfigUpdate {
  return {
    provider: settings.llm_provider,
    base_url: settings.llm_base_url,
    model: settings.llm_model,
    credential_id: settings.llm_credential_id,
    llm_timeout_seconds: settings.llm_call_timeout_seconds,
  }
}

function ChatAssistantOption({ settings }: { settings: AiModeSettings }) {
  const { data: chat } = useAssistantConfig()
  const update = useUpdateAssistantConfig()
  if (!chat) return null
  const same =
    chat.provider === settings.llm_provider && chat.base_url === settings.llm_base_url && chat.model === settings.llm_model
  if (same) return <p className="text-sm text-fg-muted">The chat assistant uses the same model.</p>
  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        className={`${secondaryButtonClasses} self-start`}
        disabled={update.isPending}
        onClick={() => update.mutate(assistantFromAgents(settings))}
      >
        Use {settings.llm_model} for the chat assistant too
      </button>
      <ErrorText error={update.error} />
    </div>
  )
}

function AiStep() {
  const { data: settings } = useAiModeSettings()
  const update = useUpdateAiModeSettings()
  const updateChat = useUpdateAssistantConfig()
  const list = useListModels()
  const [urlEdit, setUrl] = useState<string | null>(null)
  const [modelEdit, setModel] = useState<string | null>(null)
  const [apiKey, setApiKey] = useState('')
  const [chatToo, setChatToo] = useState(true)
  const createCredential = useCreateCredential()
  if (!settings) return null

  const title = 'Use AI agents? (optional)'
  const text =
    'A team of AI agents can investigate your network and write reports. Everything else works without them. They need a model server on your network: Ollama, or another one with an OpenAI-compatible API.'

  if (settings.enabled || settings.llm_provider !== 'ollama') {
    return (
      <StepCard title={title} text={text}>
        <p className="flex items-center gap-2 text-sm">
          <Badge tone={settings.enabled ? 'ok' : 'neutral'}>{settings.enabled ? 'On' : 'Off'}</Badge>
          AI Mode is already configured with {settings.llm_model}.
          <Link to="/ai/config" className="font-medium text-accent-strong hover:underline">
            Open AI settings
          </Link>
        </p>
        <ChatAssistantOption settings={settings} />
      </StepCard>
    )
  }

  const url = urlEdit ?? settings.llm_base_url
  const models = list.data?.models ?? []
  const model = modelEdit ?? (models.includes(settings.llm_model) ? settings.llm_model : (models[0] ?? ''))

  async function turnOn() {
    if (!settings) return
    const credential = apiKey
      ? await createCredential.mutateAsync({
          label: 'Model server API key (agents)',
          credential_type: 'api_token',
          secret: { token: apiKey },
        })
      : null
    const saved = await update.mutateAsync({
      enabled: true,
      llm_base_url: url,
      llm_model: model,
      // Blank keeps the key saved for this same server, and means no key for a different one.
      llm_credential_id: credential?.id ?? (url === settings.llm_base_url ? settings.llm_credential_id : null),
    })
    if (chatToo) await updateChat.mutateAsync(assistantFromAgents(saved))
  }

  return (
    <StepCard title={title} text={text}>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          setModel(null)
          list.mutate({ base_url: url, provider: 'ollama', api_key: apiKey || undefined })
        }}
      >
        <label className="flex flex-1 flex-col text-sm sm:max-w-md">
          Server address
          <input
            className={inputClasses}
            value={url}
            onChange={(e) => {
              setUrl(e.target.value)
              list.reset() // the models listed belong to the previous address
            }}
          />
        </label>
        <label className="flex flex-col text-sm">
          API key (optional)
          <input
            type="password"
            autoComplete="off"
            className={inputClasses}
            value={apiKey}
            placeholder="Only if it needs one"
            onChange={(e) => {
              setApiKey(e.target.value)
              list.reset()
            }}
          />
        </label>
        <button type="submit" className={secondaryButtonClasses} disabled={list.isPending}>
          {list.isPending ? 'Checking…' : 'Check connection'}
        </button>
      </form>
      <ErrorText error={list.error} />
      {list.data && models.length === 0 && (
        <p className="text-sm text-fg-muted">The server answered but has no models. Add one, then check again.</p>
      )}
      {models.length > 0 && (
        <div className="flex items-end gap-3">
          <label className="flex flex-col text-sm">
            Model
            <select className={inputClasses} value={model} onChange={(e) => setModel(e.target.value)}>
              {models.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className={primaryButtonClasses}
            disabled={update.isPending || createCredential.isPending || updateChat.isPending}
            onClick={() => turnOn().catch(() => {}) /* shown below from the mutations */}
          >
            Turn on AI Mode
          </button>
        </div>
      )}
      {models.length > 0 && (
        <label className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1" checked={chatToo} onChange={(e) => setChatToo(e.target.checked)} />
          <span>
            Also use this model for the chat assistant
            <span className="block text-fg-muted">
              The chat button at the bottom right then answers questions about your network. It can only read until you
              give it full access in Settings &gt; AI &gt; Chat assistant.
            </span>
          </span>
        </label>
      )}
      <ErrorText error={createCredential.error ?? update.error ?? updateChat.error} />
    </StepCard>
  )
}

const PAUSES = [3600, 6 * 3600, 12 * 3600, 24 * 3600]

const linkClasses = 'font-medium text-accent-strong hover:underline'

function WhatHappensNext({ hosted }: { hosted: boolean }) {
  return (
    <div className="max-w-2xl rounded-control border border-line p-3 text-sm">
      <p className="font-medium">What happens next</p>
      <p className="mt-1 text-fg-muted">
        The AI agents start discovering and assessing your system, following the settings you chose. Finishing takes you
        to Overview, where a tile shows their settings and health.
      </p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-fg-muted">
        <li>
          Follow their work in{' '}
          <Link to="/ai/workflow" className={linkClasses}>
            AI &gt; Workflow
          </Link>
          .
        </li>
        <li>
          Read what they found in{' '}
          <Link to="/reports" className={linkClasses}>
            Reports
          </Link>
          .
        </li>
        <li>
          See the status of a run, message by message, in{' '}
          <Link to="/ai/bus" className={linkClasses}>
            AI &gt; Advanced &gt; Bus
          </Link>
          .
        </li>
        <li>
          {hosted ? 'See what the runs actually cost in ' : 'See how fast your local model answers in '}
          <Link to={`/ai/config?tab=${hosted ? 'cost' : 'performance'}`} className={linkClasses}>
            Settings &gt; AI &gt; {hosted ? 'Cost' : 'Performance'}
          </Link>
          .
        </li>
        <li>Ask Banana about your network with the chat button at the bottom right.</li>
      </ul>
    </div>
  )
}

/** The last step: switches the agents and their loop on together, so a new installation starts working by itself. */
function StartStep() {
  const navigate = useNavigate()
  const { data: settings } = useAiModeSettings()
  const { data: status } = useAiStatus()
  const updateSettings = useUpdateAiModeSettings()
  const updateSchedule = useUpdateSchedule()
  const dismiss = useUpdateDiscoverySettings()
  const [workflow, setWorkflow] = useState(true)
  const [loopEdit, setLoop] = useState<boolean | null>(null)
  const [pauseEdit, setPause] = useState<number | null>(null)
  if (!settings || !status) return null

  const { schedule } = status
  const hosted = settings.llm_provider === 'openrouter'
  const workflowOn = settings.enabled && workflow
  const loopOn = workflowOn && (loopEdit ?? (schedule.schedule_enabled || !hosted))
  const pause = pauseEdit ?? schedule.schedule_interval_seconds
  const pending = updateSettings.isPending || updateSchedule.isPending || dismiss.isPending

  async function finish() {
    if (settings?.enabled) {
      await updateSchedule.mutateAsync({ schedule_enabled: loopOn, schedule_interval_seconds: pause })
      if (!workflowOn) await updateSettings.mutateAsync({ enabled: false })
    }
    await dismiss.mutateAsync({ setup_dismissed: true })
    navigate('/')
  }

  return (
    <StepCard title="Put Banana to work" text="Choose what runs by itself from now on. Nothing here changes until you finish.">
      {!settings.enabled && (
        <p className="rounded-control border border-amber-500/40 p-3 text-sm">
          The AI agents need a model first.{' '}
          <Link to="/setup?step=ai" className="font-medium text-accent-strong hover:underline">
            Connect one in the AI step
          </Link>
          , or finish without them: monitoring and alerts work on their own.
        </p>
      )}
      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          aria-label="AI workflow"
          checked={workflowOn}
          disabled={!settings.enabled}
          onChange={(e) => setWorkflow(e.target.checked)}
        />
        <span>
          <span className="font-medium">AI workflow</span>{' '}
          {settings.enabled && <span className="text-fg-muted">using {settings.llm_model}</span>}
          <span className="block max-w-2xl text-fg-muted">
            A team of agents that work in turn: they find devices, identify services, check health and security, and write
            a report. Banana is their harness: it decides which tools they may use, limits each run and records every step.
            Installing updates on a host always waits for your approval. Tajonaso, the offensive security agent,
            is not part of this.
          </span>
        </span>
      </label>
      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          aria-label="Loop trigger"
          checked={loopOn}
          disabled={!workflowOn}
          onChange={(e) => setLoop(e.target.checked)}
        />
        <span>
          <span className="font-medium">Loop trigger</span>
          <span className="block max-w-2xl text-fg-muted">
            Starts the agents for you, again and again: a run ends, Banana waits for the pause below, then the next run
            starts. Runs never overlap. With it off, agents run only when you click Run.
          </span>
          {hosted && (
            <span className="mt-1 block max-w-2xl text-amber-700 dark:text-amber-400">
              Your agents use OpenRouter, so every run costs money.
            </span>
          )}
        </span>
      </label>
      <label className="ml-6 flex flex-col self-start text-sm">
        Pause between runs
        <select
          className={inputClasses}
          value={pause}
          disabled={!loopOn}
          onChange={(e) => setPause(Number(e.target.value))}
        >
          {[...new Set([...PAUSES, schedule.schedule_interval_seconds])]
            .sort((a, b) => a - b)
            .map((seconds) => (
              <option key={seconds} value={seconds}>
                {formatPause(seconds)}
              </option>
            ))}
        </select>
      </label>
      {loopOn && (
        <p className="ml-6 max-w-2xl text-sm text-fg-muted">
          {schedule.last_scheduled_at
            ? 'The next run starts once the pause since the last one has passed.'
            : 'The first run starts a few seconds after you finish.'}{' '}
          The pause counts from the end of a run and keeps your model server from being busy all the time. Each run covers
          up to {schedule.max_targets} devices and stops after {schedule.max_run_minutes} minutes at most; the next one
          continues with the devices that are left. Change all of this later on the AI Workflow page and in AI settings.
        </p>
      )}
      {workflowOn && <WhatHappensNext hosted={hosted} />}
      <button
        type="button"
        className={`${primaryButtonClasses} self-start`}
        disabled={pending}
        onClick={() => finish().catch(() => {}) /* shown below from the mutations */}
      >
        {loopOn ? 'Finish and start' : 'Finish'}
      </button>
      <ErrorText error={updateSchedule.error ?? updateSettings.error ?? dismiss.error} />
    </StepCard>
  )
}

const STEPS = [
  { key: 'network', label: 'Network', Step: NetworkStep },
  { key: 'credentials', label: 'Logins', Step: CredentialsStep },
  { key: 'scan', label: 'Scan', Step: ScanStep },
  { key: 'review', label: 'Review', Step: ReviewStep },
  { key: 'alerts', label: 'Alerts', Step: AlertsStep },
  { key: 'ai', label: 'AI', Step: AiStep },
  { key: 'start', label: 'Start', Step: StartStep },
] as const

export function SetupPage() {
  const [params, setParams] = useSearchParams()
  const done = useDoneSteps()
  const index = Math.max(0, STEPS.findIndex((s) => s.key === params.get('step')))
  const { key, Step } = STEPS[index]
  const isLast = index === STEPS.length - 1
  const goTo = (i: number) => setParams({ step: STEPS[i].key })

  return (
    <div className="max-w-4xl">
      <PageHeader
        title="Set up Banana"
        description="Every step is optional and saved as you go. Leave whenever you like and come back from Overview."
      />
      <ol className="mt-6 flex flex-wrap gap-2">
        {STEPS.map((step, i) => (
          <li key={step.key}>
            <button
              type="button"
              aria-current={i === index ? 'step' : undefined}
              onClick={() => goTo(i)}
              className={`rounded-control border px-3 py-1.5 text-sm ${
                i === index ? 'border-accent font-medium text-fg' : 'border-line text-fg-muted hover:bg-fg-subtle/10'
              }`}
            >
              {i + 1}. {step.label}
              {done[step.key] && <span className="ml-2 text-xs text-emerald-600 dark:text-emerald-400">done</span>}
            </button>
          </li>
        ))}
      </ol>
      <div className="mt-4">
        <Step />
      </div>
      <div className="mt-4 flex items-center justify-between">
        <button type="button" className={secondaryButtonClasses} disabled={index === 0} onClick={() => goTo(index - 1)}>
          Back
        </button>
        {!isLast && (
          <button type="button" className={primaryButtonClasses} onClick={() => goTo(index + 1)}>
            {done[key] ? 'Next' : 'Skip'}
          </button>
        )}
      </div>
    </div>
  )
}
