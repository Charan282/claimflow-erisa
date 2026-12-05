import {
  useEffect,
  useState,
} from 'react'

export function useClaimResource<T>(
  loader: (signal: AbortSignal) => Promise<T>,
) {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    loader(controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return

        setData(result)
        setError('')
      })
      .catch((failure: unknown) => {
        if (controller.signal.aborted) return

        setError(
          failure instanceof Error
            ? failure.message
            : 'Unable to load information.',
        )
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      })

    return () => controller.abort()
  }, [loader, attempt])

  function retry() {
    setLoading(true)
    setError('')
    setAttempt((value) => value + 1)
  }

  return {
    data,
    loading,
    error,
    retry,
  }
}
