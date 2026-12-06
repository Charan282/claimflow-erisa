import { useEffect, useRef, useState } from 'react'
import type { AIResponse } from '../services/ai'
import './AIPanel.css'

interface AIPanelProps {
  title: string
  description: string
  generate: (signal: AbortSignal) => Promise<AIResponse>
}

export default function AIPanel({
  title,
  description,
  generate,
}: AIPanelProps) {
  const [result, setResult] = useState<AIResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      controller.current?.abort()
      controller.current = null
    }
  }, [])

  async function handleGenerate() {
    if (controller.current) return

    const request = new AbortController()
    controller.current = request

    setLoading(true)
    setError('')
    setResult(null)

    try {
      const response = await generate(request.signal)

      if (!request.signal.aborted) {
        setResult(response)
      }
    } catch (cause) {
      if (!request.signal.aborted) {
        setError(
          cause instanceof Error
            ? cause.message
            : 'Unable to generate AI analysis.',
        )
      }
    } finally {
      if (controller.current === request) {
        controller.current = null
        setLoading(false)
      }
    }
  }

  function handleCancel() {
    controller.current?.abort()
    controller.current = null
    setLoading(false)
    setError('')
  }

  return (
    <section className="ai-panel" aria-busy={loading}>
      <div className="ai-panel-heading">
        <div>
          <span className="ai-eyebrow">ADVISORY AI</span>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
        <span className="ai-advisory-label">
          Human review required
        </span>
      </div>

      <div className="ai-actions">
        <button
          type="button"
          className="ai-generate-button"
          onClick={handleGenerate}
          disabled={loading}
        >
          {loading
            ? 'Generating analysis...'
            : result
              ? 'Regenerate analysis'
              : 'Generate AI analysis'}
        </button>

        {loading && (
          <button
            type="button"
            className="ai-cancel-button"
            onClick={handleCancel}
          >
            Cancel
          </button>
        )}
      </div>

      {loading && (
        <div className="ai-loading" role="status">
          <span className="ai-spinner" aria-hidden="true" />
          <span>
            Analyzing verified records. Local AI generation
            may take up to a minute or longer.
          </span>
        </div>
      )}

      {error && (
        <div className="ai-error" role="alert">
          {error}
        </div>
      )}

      {result && (
        <div className="ai-result" aria-live="polite">
          <div className="ai-result-meta">
            <span>Model: {result.model}</span>
            <span>
              {new Date(result.generated_at).toLocaleString()}
            </span>
          </div>

          <div className="ai-result-content">
            {result.content}
          </div>

          <p className="ai-disclaimer">
            {result.disclaimer}
          </p>
        </div>
      )}

      {!result && !loading && !error && (
        <p className="ai-empty">
          Analysis is generated only when requested.
          AI does not modify claim records or financial totals.
        </p>
      )}
    </section>
  )
}
