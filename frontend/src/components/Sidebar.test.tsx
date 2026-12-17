import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { queryClient } from '../lib/queryClient'
import { Sidebar } from './Sidebar'

const onNavigate = vi.fn()

function renderSidebar(path = '/', collapsed = false) {
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <Sidebar collapsed={collapsed} onToggleCollapsed={() => {}} mobileOpen={false} onNavigate={onNavigate} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const links = () => within(screen.getByRole('navigation')).getAllByRole('link').map((link) => link.getAttribute('href'))

describe('Sidebar', () => {
  beforeEach(() => {
    queryClient.clear()
    onNavigate.mockClear()
  })

  it('shows five sections and opens the one you click', async () => {
    renderSidebar()
    expect(links()).toEqual(['/', '/devices', '/reports', '/ai/workflow', '/system'])

    await userEvent.click(screen.getByRole('link', { name: 'Network' }))
    expect(links()).toEqual([
      '/', '/devices', '/devices', '/services', '/discovery', '/network-map', '/networks', '/reports', '/ai/workflow', '/system',
    ])
    expect(screen.getByRole('link', { name: 'Devices' })).toHaveAttribute('aria-current', 'page')
  })

  it('keeps the technical AI pages under Advanced, without closing the mobile menu', async () => {
    renderSidebar('/ai/workflow')
    expect(screen.queryByRole('link', { name: 'Bus' })).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Advanced' }))
    expect(onNavigate).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('link', { name: 'Bus' }))
    expect(onNavigate).toHaveBeenCalledOnce()
  })

  it.each([
    ['/ai/messages', 'Messages'],
    ['/ai', 'Single run'],
    ['/ai/runs/7', 'Run history'],
    ['/ai/config', 'AI'],
    ['/devices/3', 'Devices'],
    ['/integrations/credentials', 'Credentials & Keys'],
    ['/about/audit', 'Audit log'],
  ])('opening %s directly shows where you are: %s', (path, name) => {
    renderSidebar(path)
    const current = within(screen.getByRole('navigation')).getAllByRole('link', { current: 'page' })
    expect(current.map((link) => link.textContent)).toEqual([name])
  })

  it('is one icon per section when collapsed', () => {
    renderSidebar('/devices', true)
    expect(links()).toEqual(['/', '/devices', '/reports', '/ai/workflow', '/system'])
  })
})
