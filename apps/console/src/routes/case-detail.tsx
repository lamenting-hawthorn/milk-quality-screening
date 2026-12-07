import { RiArrowLeftLine, RiFileTextLine } from '@remixicon/react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { useAlert } from '../api/queries'
import { useCaseActions } from '@/components/action-dialog'
import { CaseActions, CaseBody, CaseHeaderMeta, PriorityBadge, StatusPicker } from '@/components/case-parts'
import { EscalatedMark } from '@/components/icons'
import { Chip, EmptyState, ErrorState, LoadingBlock, ScrollRegion } from '@/components/kit'
import { usePaletteCommands } from '@/components/shell'
import { Button } from '@/components/base/buttons/button'
import { ApiError } from '../api/client'
import { ACTION_LABEL, caseTitle, isEscalated, RESOLUTION_LABEL, shortId } from '@/lib/domain'
import { useHotkeys } from '@/lib/hotkeys'
import { useSession } from '../api/session'
import { canUse } from '@/lib/domain'

export default function CaseDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { me } = useSession()
  const q = useAlert(id)
  const { request } = useCaseActions()
  const [statusOpen, setStatusOpen] = useState(false)
  const a = q.data

  useHotkeys([
    { keys: 's', handler: () => !document.querySelector('[role="dialog"]') && setStatusOpen(true), enabled: !!a },
    { keys: 'a', handler: () => !document.querySelector('[role="dialog"]') && a && request([a], 'acknowledge'), enabled: !!a },
    { keys: 'Escape', handler: () => !document.querySelector('[role="dialog"]') && nav(-1) },
  ])
  usePaletteCommands(a ? (['acknowledge', 'request_retest', 'lab_sample_taken', 'resolve'] as const).map((k) => ({ id: `d-${k}`, group: `Case ${shortId(a.id)}`, label: ACTION_LABEL[k], run: () => request([a], k) })) : [])

  if (q.isLoading) return <LoadingBlock rows={8} />
  if (q.error instanceof ApiError && q.error.status === 404) return <EmptyState title="This case does not exist" figure="query">It may belong to another union, or the link is wrong.<Link to="/cases" className="mt-2 text-status-blue-text">Back to cases</Link></EmptyState>
  if (q.error || !a) return <ErrorState error={q.error} onRetry={() => q.refetch()} />

  return (
    <div className="flex h-full flex-col">
      <header className="flex min-h-11 shrink-0 flex-wrap items-center gap-2 border-b border-separator-border px-4 py-1.5">
        <Link to="/cases" className="t-fast grid size-8 place-items-center rounded-md text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary" aria-label="Back to cases"><RiArrowLeftLine className="size-4" aria-hidden /></Link>
        <h1 className="text-body-2-medium">{caseTitle(a)}</h1>
        {isEscalated(a) && <Chip tone="brand"><EscalatedMark className="size-3" /> Escalated to a person</Chip>}
        <div className="ml-auto flex items-center gap-2">
          <StatusPicker alert={a} compact={false} open={statusOpen} onOpenChange={setStatusOpen} />
          {canUse(me.role, 'reports') && (
            <Button variant="ghost" size="small" data-testid="case-summary" onClick={() => nav(`/reports?case=${a.id}`)}><RiFileTextLine aria-hidden /> Case summary</Button>
          )}
        </div>
      </header>
      <ScrollRegion>
        <div className="mx-auto flex max-w-[1100px] flex-col gap-4 p-4">
          <div className="flex flex-col gap-2">
            <CaseHeaderMeta alert={a} />
            <div className="flex flex-wrap items-center gap-3 text-caption-1-regular">
              <PriorityBadge alert={a} />
              <Chip>Score {a.score.toFixed(2)}</Chip>
              {a.resolution && <Chip tone="ok">Resolution: {(RESOLUTION_LABEL[a.resolution] ?? a.resolution)}</Chip>}
            </div>
            <CaseActions alert={a} />
          </div>
          <CaseBody alert={a} wide />
        </div>
      </ScrollRegion>
    </div>
  )
}
