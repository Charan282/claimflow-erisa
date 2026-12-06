import './DemoNotice.css'

export default function DemoNotice() {
  if (
    import.meta.env.VITE_CLAIMFLOW_DEMO_MODE !== 'true'
  ) {
    return null
  }

  return (
    <aside className="demo-notice" role="note">
      <strong>Hosted demonstration</strong>

      <p>
        Fictional sample data only. This workspace is
        shared and changes may be reset. Do not enter
        real patient information.
      </p>

      <p>
        AI generation is temporarily unavailable in this
        hosted demo. The local application supports
        AI summaries through Ollama.
      </p>
    </aside>
  )
}
