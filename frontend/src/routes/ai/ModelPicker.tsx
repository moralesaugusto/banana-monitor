import type { ReactNode } from 'react'
import { useListModels } from '../../api/aiMode'

/** A model name that can be typed, or picked from the list the server itself gives. */
export function ModelPicker({
  label,
  value,
  onChange,
  connection,
  inputClasses,
  buttonClasses,
}: {
  label: ReactNode
  value: string
  onChange: (model: string) => void
  connection: { base_url: string; provider: string; credential_id?: number | null; api_key?: string }
  inputClasses: string
  buttonClasses: string
}) {
  const list = useListModels()
  // A list belongs to the server it was loaded from: hide it once the form points somewhere else.
  const current = list.variables?.base_url === connection.base_url && list.variables.provider === connection.provider
  const models = current ? list.data?.models : undefined

  return (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-1">
        {label}
        <input className={`${inputClasses} font-mono`} value={value} onChange={(e) => onChange(e.target.value)} />
      </label>
      <div className="flex items-end gap-2">
        <button type="button" className={`${buttonClasses} shrink-0`} disabled={list.isPending} onClick={() => list.mutate(connection)}>
          {list.isPending ? 'Loading…' : 'Load models'}
        </button>
        {models && models.length > 0 && (
          <select
            aria-label="Available models"
            className={`${inputClasses} min-w-0 flex-1 font-mono`}
            value={models.includes(value) ? value : ''}
            onChange={(e) => onChange(e.target.value)}
          >
            <option value="" disabled>
              Choose a model…
            </option>
            {models.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        )}
      </div>
      {current && list.isError && <span className="text-xs text-red-600 dark:text-red-400">{list.error.message}</span>}
      {models && (
        <span className="text-xs text-fg-muted">
          {models.length} model(s) on {list.data?.base_url}
        </span>
      )}
    </div>
  )
}
