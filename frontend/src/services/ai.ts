export interface AIResponse {
  task: string
  content: string
  model: string
  generated_at: string
  advisory_only: boolean
  disclaimer: string
}

export interface DashboardAIRequest {
  start_date?: string | null
  end_date?: string | null
  account_id?: string | null
  payer_name?: string | null
}

export class AIRequestError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'AIRequestError'
    this.status = status
  }
}

async function requestAI(
  endpoint: string,
  payload?: DashboardAIRequest,
  signal?: AbortSignal,
): Promise<AIResponse> {
  const response = await fetch(`/api/ai${endpoint}`, {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    signal,
    headers: {
      Accept: 'application/json',
      ...(payload !== undefined
        ? { 'Content-Type': 'application/json' }
        : {}),
    },
    ...(payload !== undefined
      ? { body: JSON.stringify(payload) }
      : {}),
  })

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session has expired. Please sign in again.',
      403: 'This AI request is not permitted.',
      404: 'The requested claim was not found.',
      422: 'The supplied report filters are invalid.',
      429: 'AI is busy or the request limit was reached. Try again shortly.',
      502: 'AI returned an unusable response. Please try again.',
      503: 'AI provider is unavailable. Your records remain accessible.',
    }

    if (response.status === 429) {
      const retryHeader = response.headers.get('Retry-After')

      if (retryHeader && /^[0-9]{1,6}$/.test(retryHeader)) {
        const seconds = Math.max(
          1,
          Math.min(Number(retryHeader), 86400),
        )

        const wait = seconds < 60
          ? `${seconds} second(s)`
          : `${Math.ceil(seconds / 60)} minute(s)`

        throw new AIRequestError(
          429,
          `AI request limit reached. Try again in ${wait}.`,
        )
      }
    }

    throw new AIRequestError(
      response.status,
      messages[response.status] ??
        'Unable to generate AI analysis.',
    )
  }

  const result: AIResponse = await response.json()

  if (
    typeof result.content !== 'string' ||
    !result.content.trim() ||
    typeof result.model !== 'string' ||
    typeof result.generated_at !== 'string' ||
    typeof result.disclaimer !== 'string' ||
    result.advisory_only !== true
  ) {
    throw new Error('AI returned an invalid response.')
  }

  return result
}

export function generateClaimSummary(
  claimId: number,
  signal?: AbortSignal,
): Promise<AIResponse> {
  return requestAI(
    `/claims/${claimId}/summary`,
    undefined,
    signal,
  )
}

export function generateDashboardNarrative(
  filters: DashboardAIRequest,
  signal?: AbortSignal,
): Promise<AIResponse> {
  return requestAI(
    '/dashboard/narrative',
    filters,
    signal,
  )
}
