export function WorkspaceShell({
  statusBanner,
  errorBanner,
  taskPanel,
  workSurface,
  evidencePanel,
  communicationPanel,
}) {
  return (
    <div className="space-y-4">
      {errorBanner && (
        <div role="alert" className="rounded border border-red-400/50 bg-black p-3 text-xs text-red-400">
          {errorBanner}
        </div>
      )}

      {statusBanner && (
        <div role="status" className="rounded border border-emerald-400/50 bg-black p-3 text-xs text-emerald-400">
          {statusBanner}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 lg:items-start">
        <aside aria-label="Scenario task and SLA" className="lg:col-span-3">
          {taskPanel}
        </aside>

        <div className="space-y-4 lg:col-span-6">
          <section aria-label="Primary work surface">{workSurface}</section>
          <section aria-label="Logs, terminal, and evidence">{evidencePanel}</section>
        </div>

        <aside aria-label="Team communication" className="lg:col-span-3">
          {communicationPanel}
        </aside>
      </div>
    </div>
  );
}
