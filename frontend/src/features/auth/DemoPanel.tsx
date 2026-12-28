import { ApiError } from '../../api/client'
import { Banner } from '../../ui/Banner'
import { Button } from '../../ui/Button'
import { useDemo, useStartDemo } from './session'

/** S1 "Try the demo" (ADR-0026). Shown only when the server has the demo switched on. */
export function DemoPanel() {
  const demo = useDemo()
  const start = useStartDemo()
  if (!demo.data?.available) return null
  const message =
    start.error instanceof ApiError && start.error.status > 0
      ? start.error.message
      : 'Service unavailable. Try again shortly.'
  return (
    <section
      aria-labelledby="demo-title"
      className="rounded-lg border border-rule bg-paper p-6 flex flex-col gap-4"
    >
      <h2 id="demo-title" className="heading-6">
        Try the demo
      </h2>
      <p className="body-6 text-ink-muted">
        No account needed. You get a private space for 2 hours, then your scans are deleted. Nobody
        else using the demo can see them.
      </p>
      {start.isError && <Banner tone="error">{message}</Banner>}
      <Button
        variant="secondary"
        loading={start.isPending}
        loadingLabel="Opening demo"
        onClick={() => start.mutate()}
      >
        Open demo
      </Button>
    </section>
  )
}
