
export interface HealthResponse {
  status: string
  service: string
}

export async function checkHealth(
  signal?: AbortSignal,
): Promise<HealthResponse> {
  const response = await fetch('/api/health', {
    signal,
  })

  if (!response.ok) {
    throw new Error(
      `Health check failed: HTTP ${response.status}`,
    )
  }

  const data: HealthResponse = await response.json()

  if (
    data.status !== 'healthy' ||
    data.service !== 'claimflow-api'
  ) {
    throw new Error('Unexpected API health response')
  }

  return data
}
