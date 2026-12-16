import { useAiModeSettings, useAiStatus } from '../api/aiMode'
import { useAlertRules } from '../api/alerts'
import { useDevices } from '../api/devices'
import { useIntegrations } from '../api/integrations'
import { useNetworks } from '../api/networks'
import { useServices } from '../api/services'

export type SetupStepKey = 'network' | 'credentials' | 'scan' | 'review' | 'alerts' | 'ai' | 'start'

/** Which wizard steps already have something configured, read from the real data so a rerun starts out ticked. */
export function useDoneSteps(): Record<SetupStepKey, boolean> {
  const { data: networks } = useNetworks()
  const { data: integrations } = useIntegrations()
  const { data: devices } = useDevices()
  const { data: services } = useServices()
  const { data: rules } = useAlertRules()
  const { data: ai } = useAiModeSettings()
  const { data: status } = useAiStatus()
  return {
    network: (networks?.length ?? 0) > 0,
    credentials: integrations?.some((i) => i.credential_id !== null) ?? false,
    scan: devices?.some((d) => d.network_id !== null) ?? false,
    review: services?.some((s) => s.managed) ?? false,
    alerts: rules?.some((r) => r.enabled) ?? false,
    ai: ai?.enabled ?? false,
    start: (ai?.enabled && status?.schedule.schedule_enabled) ?? false,
  }
}
