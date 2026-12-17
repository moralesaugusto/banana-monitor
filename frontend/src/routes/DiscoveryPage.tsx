import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  defaultAcceptPayload,
  defaultServiceType,
  useAcceptService,
  useDiscoveredCandidates,
  useIgnoreCandidate,
  type DiscoveredCandidate,
  type ServiceCandidateAttrs,
} from '../api/discovery'
import { useDevices } from '../api/devices'
import { useDiscoverySettings, useUpdateDiscoverySettings } from '../api/system'
import { SERVICE_TYPES, type ServiceType } from '../api/types'
import { Badge } from '../components/Badge'
import { SshHostKeysCard } from '../components/SshHostKeysCard'
import { Card } from '../components/Card'
import { PageHeader } from '../components/PageHeader'

const selectClasses = 'rounded-control border border-line bg-surface px-2 py-1 text-xs text-fg'
const acceptButtonClasses = 'rounded-control bg-accent px-2 py-1 text-xs font-medium text-on-accent hover:brightness-95'

/** Friendly labels for a discovery probe's best-effort product guess
 * (raw_attributes.suggested_integration_type) - see internal notes'
 * fingerprinting section. Never a hard classification. */
const SUGGESTION_LABELS: Record<string, string> = {
  generic_ssh: 'Generic (SSH)',
  adguard_home: 'AdGuard Home',
  homebridge: 'Homebridge',
  omada: 'TP-Link Omada',
}

function ServiceCandidateRow({ candidate }: { candidate: DiscoveredCandidate }) {
  const acceptService = useAcceptService()
  const ignore = useIgnoreCandidate()
  const attrs = candidate.raw_attributes as ServiceCandidateAttrs
  const [serviceType, setServiceType] = useState<ServiceType>(defaultServiceType(attrs))

  const suggestedIntegration = attrs.suggested_integration_type
  const suggestionLabel = suggestedIntegration
    ? (SUGGESTION_LABELS[suggestedIntegration] ?? suggestedIntegration)
    : null

  function handleAccept() {
    const config =
      serviceType === 'tcp'
        ? { host: attrs.ip, port: attrs.port }
        : { url: `${serviceType}://${attrs.ip}:${attrs.port}` }
    acceptService.mutate({ candidateId: candidate.id, serviceType, config })
  }

  return (
    <tr className="border-b border-line last:border-b-0">
      <td className="px-4 py-2.5 align-top">
        <div className="font-mono">
          {attrs.ip}:{attrs.port} <span className="text-fg-muted">({attrs.protocol})</span>
        </div>
        {attrs.http?.title && <div className="text-xs text-fg-muted">{attrs.http.title}</div>}
        {attrs.tls?.common_name && (
          <div className="text-xs text-fg-muted">TLS CN: {attrs.tls.common_name}</div>
        )}
        {attrs.banner && (
          <div className="truncate text-xs text-fg-muted" title={attrs.banner}>
            banner: {attrs.banner}
          </div>
        )}
        {attrs.nmap_service?.product && (
          <div className="text-xs text-fg-muted">
            nmap: {attrs.nmap_service.product}
            {attrs.nmap_service.version && ` ${attrs.nmap_service.version}`}
          </div>
        )}
        {suggestionLabel && (
          <div className="mt-1">
            <Badge tone="info">Looks like: {suggestionLabel}</Badge>
          </div>
        )}
      </td>
      <td className="px-4 py-2.5 align-top text-xs text-fg-muted">
        seen {candidate.times_seen}x, via {candidate.discovered_via}
      </td>
      <td className="px-4 py-2.5 align-top">
        <div className="flex flex-wrap items-center gap-2">
          <select
            className={selectClasses}
            value={serviceType}
            onChange={(e) => setServiceType(e.target.value as ServiceType)}
          >
            {SERVICE_TYPES.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
          <button type="button" className={acceptButtonClasses} onClick={handleAccept}>
            Monitor
          </button>
          <button
            type="button"
            className="text-xs text-fg-muted hover:underline"
            onClick={() => ignore.mutate(candidate.id)}
          >
            Ignore
          </button>
          {suggestedIntegration && (
            <Link
              to="/integrations"
              state={{
                prefillIntegration: { type_key: suggestedIntegration, host: attrs.ip, port: attrs.port },
              }}
              className="text-xs font-medium text-accent-strong hover:underline"
            >
              Configure as {suggestionLabel}
            </Link>
          )}
        </div>
      </td>
    </tr>
  )
}

function AutoAcceptToggle() {
  const { data: settings } = useDiscoverySettings()
  const update = useUpdateDiscoverySettings()
  if (!settings) return null
  return (
    <div className="mt-4 flex flex-col gap-2 text-sm">
      <label
        className="flex items-center gap-2"
        title="New services are monitored as soon as they are seen, without waiting for review. Ignored services stay ignored."
      >
        <input
          type="checkbox"
          checked={settings.auto_accept_services}
          disabled={update.isPending}
          onChange={(e) => update.mutate({ auto_accept_services: e.target.checked })}
        />
        Automatically monitor services as they are discovered
      </label>
      <label
        className="flex items-center gap-2"
        title="Trusts the SSH key of a host the first time Banana sees it, so it can log in without waiting for your approval. A changed key is handled by the re-pin setting in Settings > General."
      >
        <input
          type="checkbox"
          checked={!settings.ssh_hostkey_approval}
          disabled={update.isPending}
          onChange={(e) => update.mutate({ ssh_hostkey_approval: !e.target.checked })}
        />
        Automatically approve SSH host keys
      </label>
    </div>
  )
}

export function DiscoveryPage() {
  const { data: candidates, isLoading } = useDiscoveredCandidates()
  const { data: devices } = useDevices()
  const acceptService = useAcceptService()
  const ignore = useIgnoreCandidate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Sequential, not Promise.all: each call refetches the candidates list, and the backend registers
  // services with the live scheduler one at a time anyway.
  async function forEach(items: DiscoveredCandidate[], action: (candidate: DiscoveredCandidate) => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      for (const candidate of items) await action(candidate)
    } catch (cause) {
      setError(`Stopped before the end: ${(cause as Error).message}`)
    } finally {
      setBusy(false)
    }
  }
  const monitorAll = (items: DiscoveredCandidate[]) =>
    forEach(items, (candidate) => acceptService.mutateAsync(defaultAcceptPayload(candidate)))
  const ignoreAll = (items: DiscoveredCandidate[], name: string) => {
    if (confirm(`Ignore ${items.length} service(s) on ${name}? They will not be offered again.`))
      void forEach(items, (candidate) => ignore.mutateAsync(candidate.id))
  }

  const groups = new Map<string, DiscoveredCandidate[]>()
  for (const candidate of candidates ?? []) {
    const ip = String(candidate.raw_attributes.ip)
    groups.set(ip, [...(groups.get(ip) ?? []), candidate])
  }
  const names = new Map(devices?.map((device) => [device.primary_ip, device.display_name]))

  return (
    <div>
      <PageHeader
        title="Discovery"
        description="Services seen on your networks, grouped by device and waiting for you. Monitor the ones you care about and ignore the rest. Services that are not seen again for 30 days drop off this list."
        actions={
          <button
            type="button"
            className="rounded-control bg-accent px-3 py-1.5 text-sm font-medium text-on-accent transition-colors hover:brightness-95 disabled:opacity-50"
            onClick={() => monitorAll(candidates ?? [])}
            disabled={busy || !candidates || candidates.length === 0}
          >
            {busy ? 'Working…' : `Monitor all (${candidates?.length ?? 0})`}
          </button>
        }
      />

      <AutoAcceptToggle />
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}

      <div className="mt-6 overflow-x-auto">
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line text-fg-muted">
                <th className="px-4 py-2.5 font-medium">Details</th>
                <th className="px-4 py-2.5 font-medium">Seen</th>
                <th className="px-4 py-2.5 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr>
                  <td className="px-4 py-3 text-fg-muted" colSpan={3}>
                    Loading…
                  </td>
                </tr>
              )}
              {candidates?.length === 0 && (
                <tr>
                  <td className="px-4 py-3 text-fg-muted" colSpan={3}>
                    Nothing pending review. Trigger a scan from the Networks page.
                  </td>
                </tr>
              )}
              {/* Device candidates auto-provision into real Devices on first
                  observation now (see internal notes), so this queue only
                  ever holds service candidates. */}
              {[...groups].map(([ip, items]) => {
                const name = names.get(ip) ?? ip
                return (
                  <Fragment key={ip}>
                    <tr className="border-b border-line bg-fg-subtle/5">
                      <th scope="rowgroup" colSpan={2} className="px-4 py-2 font-medium">
                        {name}
                        {name !== ip && <span className="ml-2 font-mono text-xs font-normal text-fg-muted">{ip}</span>}
                        <span className="ml-2 text-xs font-normal text-fg-muted">
                          {items.length} {items.length === 1 ? 'service' : 'services'}
                        </span>
                      </th>
                      <td className="whitespace-nowrap px-4 py-2">
                        <button
                          type="button"
                          className={`${acceptButtonClasses} disabled:opacity-50`}
                          aria-label={`Monitor all on ${name}`}
                          disabled={busy}
                          onClick={() => monitorAll(items)}
                        >
                          Monitor all
                        </button>
                        <button
                          type="button"
                          className="ml-2 text-xs text-fg-muted hover:underline disabled:opacity-50"
                          aria-label={`Ignore all on ${name}`}
                          disabled={busy}
                          onClick={() => ignoreAll(items, name)}
                        >
                          Ignore all
                        </button>
                      </td>
                    </tr>
                    {items.map((candidate) => (
                      <ServiceCandidateRow key={candidate.id} candidate={candidate} />
                    ))}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </Card>
      </div>
      <SshHostKeysCard />
    </div>
  )
}
