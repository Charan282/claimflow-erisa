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
        Hosted AI, when enabled, sends restricted fictional
        financial and workflow facts to an external AI provider.
        Patient identifiers, hospital and payer identities,
        and communication notes are excluded.
      </p>
    </aside>
  )
}
