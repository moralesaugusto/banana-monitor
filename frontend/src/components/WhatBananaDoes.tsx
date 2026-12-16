import { Link } from 'react-router-dom'
import { Card } from './Card'
import { AlertsIcon, DevicesIcon, DiscoveryIcon, EventsIcon, IntegrationsIcon, SparkIcon } from './icons'

const CAPABILITIES = [
  {
    to: '/discovery',
    icon: DiscoveryIcon,
    title: 'Find',
    text: 'Scans your networks, lists the devices it finds, and proposes their services for you to review.',
  },
  {
    to: '/integrations',
    icon: IntegrationsIcon,
    title: 'Connect',
    text: 'Reads richer detail over SSH, from Proxmox VE, and through HTTP or TCP checks. Credentials are stored encrypted.',
  },
  {
    to: '/devices',
    icon: DevicesIcon,
    title: 'Watch',
    text: 'Checks devices and the services you accept on a schedule, and keeps their status, latency and history.',
  },
  {
    to: '/alerts',
    icon: AlertsIcon,
    title: 'Alert',
    text: 'Raises an alert only when a problem persists, so a flapping service does not flood you.',
  },
  {
    to: '/events',
    icon: EventsIcon,
    title: 'Explain',
    text: 'Records every status change, alert and discovery as an event, so you can see what happened and when.',
  },
  {
    to: '/ai',
    icon: SparkIcon,
    title: 'Investigate',
    text: 'Optional AI agents explore the network and write reports. A harness around each model limits what it may do and records every step.',
  },
]

/** A short, static explanation of what the platform is for and how its parts fit together. */
export function WhatBananaDoes() {
  return (
    <Card className="p-5">
      <h2 className="text-base font-semibold">What Banana does</h2>
      <p className="mt-0.5 text-xs text-fg-subtle">
        <span className="font-medium text-fg-muted">B</span>uilt-in <span className="font-medium text-fg-muted">A</span>lerting
        for <span className="font-medium text-fg-muted">N</span>etworks, <span className="font-medium text-fg-muted">A</span>
        ppliances, <span className="font-medium text-fg-muted">N</span>odes and <span className="font-medium text-fg-muted">A</span>pps
      </p>
      <p className="mt-1 max-w-3xl text-sm text-fg-muted">
        Banana is a self-hosted monitor for your home network. It discovers what is on the LAN, checks that it is working,
        and tells you when it is not and why. It runs as one process on a machine you own and keeps its data there. The exception is an outside AI
        service you connect yourself: with OpenRouter, what the agents or the chat assistant read about your network is sent
        to it.
      </p>
      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {CAPABILITIES.map((item) => (
          <Link
            key={item.title}
            to={item.to}
            className="group flex gap-3 rounded-control border border-line p-3 transition-colors hover:bg-fg-subtle/10"
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line text-fg-muted group-hover:text-fg">
              <item.icon className="h-[18px] w-[18px]" />
            </span>
            <span>
              <span className="block text-sm font-medium">{item.title}</span>
              <span className="mt-0.5 block text-xs text-fg-muted">{item.text}</span>
            </span>
          </Link>
        ))}
      </div>
    </Card>
  )
}
