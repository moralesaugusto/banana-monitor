import { useState } from 'react'
import { type TelegramUpdate, useTelegramConfig, useTelegramTest, useUpdateTelegramConfig } from '../api/telegram'
import { Card } from './Card'
import { SaveBar } from './SaveBar'

const inputClasses =
  'mt-1 rounded-control border border-line bg-surface px-2 py-1 text-sm text-fg focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent'

/** Bot token, allowed chats and what is pushed to them. */
export function TelegramCard() {
  const { data: config } = useTelegramConfig()
  const update = useUpdateTelegramConfig()
  const test = useTelegramTest()
  const [token, setToken] = useState('')
  const [chatIds, setChatIds] = useState<string | null>(null)
  if (!config) return null
  const chatText = chatIds ?? config.chat_ids.join(', ')

  function save(patch: TelegramUpdate = {}) {
    const ids = chatText
      .split(/[\s,]+/)
      .filter(Boolean)
      .map(Number)
    update.mutate(
      { bot_token: token || undefined, chat_ids: ids.filter((n) => Number.isInteger(n)), ...patch },
      {
        onSuccess: () => {
          setToken('')
          setChatIds(null)
        },
      },
    )
  }

  return (
    <Card className="p-4">
      <form
        id="telegram-form"
        onSubmit={(e) => {
          e.preventDefault()
          save()
        }}
      >
        <SaveBar
          title="Telegram"
          description="Talk to the assistant from Telegram, ask for reports as PDF and receive alerts. The bot polls Telegram, so no inbound port is needed."
          saving={update.isPending}
          saved={update.isSuccess}
          error={update.error?.message ?? null}
        />
        <div className="mt-4 flex flex-col gap-4">
          <label className="flex items-center gap-2 text-sm font-medium">
            <input
              type="checkbox"
              checked={config.enabled}
              onChange={(e) => save({ enabled: e.target.checked })}
            />
            Enable the bot
          </label>
          <label className="flex flex-col text-sm">
            Bot token {config.token_set && <span className="text-xs text-fg-muted">(saved; paste a new one to replace it)</span>}
            <input
              type="password"
              autoComplete="off"
              className={`${inputClasses} max-w-md`}
              placeholder="From @BotFather"
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
          </label>
          <label className="flex flex-col text-sm">
            Allowed chat ids
            <input
              className={`${inputClasses} max-w-md`}
              placeholder="123456789"
              value={chatText}
              onChange={(e) => setChatIds(e.target.value)}
            />
            <span className="mt-1 text-xs text-fg-muted">
              Message your bot once; it replies with your chat id. Only these chats get answers.
            </span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={config.notify_alerts}
              onChange={(e) => save({ notify_alerts: e.target.checked })}
            />
            Send alert changes to these chats
          </label>
          <div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={config.notify_ai_reports}
                onChange={(e) => save({ notify_ai_reports: e.target.checked })}
              />
              Send AI-generated reports to these chats automatically
            </label>
            <span className="mt-1 block text-xs text-fg-muted">
              Covers every way a report gets saved - an explicit /report ai, a scheduled run, or an
              agent escalation chain (e.g. the discoverer finds something, the team investigates, reporter
              writes it up). Off: the report is still saved on the Reports page, just not pushed here.
            </span>
          </div>
          <div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={config.notify_cost_budget}
                onChange={(e) => save({ notify_cost_budget: e.target.checked })}
              />
              Send a cost-budget alert to these chats
            </label>
            <span className="mt-1 block text-xs text-fg-muted">
              Fires once, the first time actual OpenRouter spend crosses the budget set under AI
              Settings &gt; General. Off: the budget warning still shows on the Cost panel, just not
              pushed here.
            </span>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded-control border border-line bg-surface px-3 py-1.5 text-sm font-medium text-fg hover:bg-fg-subtle/10 disabled:opacity-50"
              disabled={test.isPending || !config.enabled}
              onClick={() => test.mutate()}
            >
              Send test message
            </button>
            {test.isSuccess && <span className="text-xs text-fg-muted">Sent.</span>}
            {test.error && <span className="text-xs text-red-600 dark:text-red-400">{test.error.message}</span>}
          </div>
        </div>
      </form>
    </Card>
  )
}
