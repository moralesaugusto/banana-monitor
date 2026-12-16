import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { queryClient } from '../../lib/queryClient'
import { server } from '../../test/mswServer'
import { KnowledgeHub } from './KnowledgeHub'

describe('KnowledgeHub', () => {
  beforeEach(() => queryClient.clear())

  it.each([
    [true, ['Browse', 'Map', 'Settings', 'How it works']],
    [false, ['Browse', 'Settings']],
  ])('with the knowledge base on=%s offers %s', async (on, tabs) => {
    server.use(http.get('/api/ai-mode/settings', () => HttpResponse.json({ knowledge_base_enabled: on })))
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/ai/knowledge']}>
          <KnowledgeHub />
        </MemoryRouter>
      </QueryClientProvider>,
    )
    await waitFor(() => expect(queryClient.isFetching()).toBe(0))
    await waitFor(() => expect(screen.getAllByRole('link').map((link) => link.textContent)).toEqual(tabs))
  })
})
