import { useEffect, useRef, useState } from 'react'
import type { AIResponse } from '../services/ai'
import './AIPanel.css'

interface AIPanelProps {
  title: string
  description: string
  generate: (signal: AbortSignal) => Promise<AIResponse>
}


function renderInline(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map(
    (part, index) =>
      part.startsWith('**') && part.endsWith('**')
        ? <strong key={index}>{part.slice(2, -2)}</strong>
        : part,
  )
}

function FormattedAIContent({
  content,
}: {
  content: string
}) {
  return (
    <div className="ai-formatted-content">
      {content.split(/\r?\n/).map((raw, index) => {
        const line = raw.trim()

        if (!line) return null

        const heading = line.match(
          /^#{1,6}\s+(.+)$/,
        )

        const boldHeading = line.match(
          /^\*\*(.+?)\*\*:?\s*$/,
        )

        if (heading || boldHeading) {
          return (
            <h3 key={index}>
              {renderInline(
                (heading || boldHeading)![1],
              )}
            </h3>
          )
        }

        const bullet = line.match(/^[-*•]\s+(.+)$/)

        if (bullet) {
          return (
            <div className="ai-bullet" key={index}>
              <span aria-hidden="true">•</span>
              <span>{renderInline(bullet[1])}</span>
            </div>
          )
        }

        return (
          <p key={index}>
            {renderInline(line)}
          </p>
        )
      })}
    </div>
  )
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

      {import.meta.env.VITE_CLAIMFLOW_DEMO_MODE === 'true' && (
        <div className="ai-hosted-notice" role="note">
          <strong>Hosted AI demonstration</strong>
          <p>
            When enabled, AI uses restricted fictional financial
            and workflow facts through an external provider.
            Shared limits: one request per minute and
            30 requests per rolling 24 hours, per instance.
          </p>
          <p>
            AI-generated recommendations require analyst review.
          </p>
        </div>
      )}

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
            Stop waiting
          </button>
        )}
      </div>

      {loading && (
        <div className="ai-loading" role="status">
          <span className="ai-spinner" aria-hidden="true" />
          <span>
            Analyzing verified records. Generation time
            depends on provider availability.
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
            <FormattedAIContent
              content={result.content}
            />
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
