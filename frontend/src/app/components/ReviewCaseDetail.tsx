import { formatDistanceToNow } from 'date-fns';
import {
  AlertTriangle,
  ClipboardList,
  FileWarning,
  ShieldAlert,
} from 'lucide-react';
import { ConfidenceMeter } from './ConfidenceMeter';
import { StatusTimeline } from './StatusTimeline';
import { ReviewFieldsBreakdown } from './ReviewFieldsBreakdown';
import {
  getReviewRecommendationLabel,
  ReviewPriority,
  ReviewQueueItem,
  ReviewRecommendation,
} from '../../lib/dashboard';

function priorityClasses(priority: ReviewPriority) {
  if (priority === 'high') return 'bg-destructive/10 text-destructive border-destructive/25';
  if (priority === 'medium') return 'bg-warning/10 text-warning border-warning/25';
  return 'bg-primary/10 text-primary border-primary/20';
}

function statusClasses(status: string) {
  if (status === 'approved') return 'bg-success/10 text-success border-success/25';
  if (status === 'denied') return 'bg-destructive/10 text-destructive border-destructive/25';
  if (status === 'more_info_needed') return 'bg-warning/10 text-warning border-warning/25';
  return 'bg-muted text-muted-foreground border-border';
}

function recommendationAccent(recommendation: ReviewRecommendation) {
  if (recommendation === 'approve') return 'text-success';
  if (recommendation === 'request_info') return 'text-warning';
  if (recommendation === 'escalate') return 'text-destructive';
  return 'text-primary';
}

function confidenceCaption(score: number) {
  if (score >= 85) return 'Strong evidence package. Reviewer can clear the next step quickly.';
  if (score >= 70) return 'Mostly complete, but the case should be verified before advancing.';
  if (score >= 55) return 'Borderline signal quality. Manual validation is recommended.';
  return 'Automation does not have enough signal to advance without human intervention.';
}

interface ReviewCaseDetailProps {
  selected: ReviewQueueItem;
  stagedAction?: ReviewRecommendation;
  onStageAction: (action: ReviewRecommendation) => void;
}

export function ReviewCaseDetail({ selected, stagedAction, onStageAction }: ReviewCaseDetailProps) {
  const reviewFields = selected.request.reviewFields ?? [];

  return (
    <div className="flex flex-col flex-1 min-h-0">
      {/* Header */}
      <div className="px-5 py-4 border-b border-border">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-lg font-bold">{selected.request.patientName}</span>
              <span
                className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${statusClasses(selected.request.status)}`}
              >
                {selected.request.status.replaceAll('_', ' ')}
              </span>
              <span
                className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${priorityClasses(selected.reviewPriority)}`}
              >
                {selected.reviewPriority} priority
              </span>
              {stagedAction && (
                <span className="inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold bg-success/10 text-success border-success/25">
                  {getReviewRecommendationLabel(stagedAction)}
                </span>
              )}
            </div>
            <div className="mt-1 text-sm text-muted-foreground">{selected.request.procedureName}</div>
            <div className="mt-2 text-[10px] uppercase tracking-[0.16em] text-muted-foreground/45">
              Updated {formatDistanceToNow(new Date(selected.request.lastUpdated), { addSuffix: true })} ·{' '}
              {selected.patient?.insuranceProvider || 'Insurance pending'}
            </div>
          </div>
          <div className="text-right flex-none">
            <div className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground/45 mb-1">
              Recommended Reviewer Action
            </div>
            <div className={`text-sm font-semibold ${recommendationAccent(selected.recommendedAction)}`}>
              {getReviewRecommendationLabel(selected.recommendedAction)}
            </div>
          </div>
        </div>
      </div>

      {/* Scrollable content */}
      <div className="flex-1 overflow-y-auto">
        {/* Top row: confidence + reasons + evidence */}
        <div className="grid gap-4 p-5 xl:grid-cols-[15rem_minmax(0,1fr)]">
          <div className="rounded border border-border/60 bg-accent/25 p-4">
            <ConfidenceMeter
              score={selected.confidenceScore}
              label="Reviewer confidence"
              caption={confidenceCaption(selected.confidenceScore)}
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded border border-border/60 bg-accent/20 p-4">
              <div className="flex items-center gap-2 mb-3">
                <AlertTriangle className="size-4 text-warning" />
                <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground/55">
                  Why It Reached HITL
                </span>
              </div>
              <div className="space-y-2">
                {selected.reasons.map((reason) => (
                  <div key={reason} className="text-sm text-muted-foreground leading-relaxed">
                    {reason}
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded border border-border/60 bg-accent/20 p-4">
              <div className="flex items-center gap-2 mb-3">
                <ClipboardList className="size-4 text-primary" />
                <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground/55">
                  Evidence On Hand
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {selected.evidence.length > 0 ? (
                  selected.evidence.map((entry) => (
                    <span
                      key={entry}
                      className="inline-flex items-center rounded border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground"
                    >
                      {entry}
                    </span>
                  ))
                ) : (
                  <span className="text-sm text-muted-foreground">
                    No supporting evidence has been synchronized yet.
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Field-level confidence (only renders when reviewFields exist) */}
        {reviewFields.length > 0 && (
          <div className="px-5 pb-4">
            <ReviewFieldsBreakdown fields={reviewFields} />
          </div>
        )}

        {/* Bottom row: timeline + missing artifacts + agent notes */}
        <div className="grid gap-4 px-5 pb-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="rounded border border-border/60 overflow-hidden">
            <div className="flex items-center gap-2 px-4 py-3 border-b border-border/60 bg-card">
              <ShieldAlert className="size-4 text-primary" />
              <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground/55">
                Workflow + Automation Trace
              </span>
            </div>
            <div className="p-4">
              <StatusTimeline request={selected.request} run={selected.run} />
            </div>
          </div>

          <div className="space-y-4">
            <div className="rounded border border-border/60 bg-card p-4">
              <div className="flex items-center gap-2 mb-3">
                <FileWarning className="size-4 text-warning" />
                <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground/55">
                  Missing Or Requested
                </span>
              </div>
              {selected.missingArtifacts.length > 0 ? (
                <div className="space-y-2">
                  {selected.missingArtifacts.map((artifact) => (
                    <div key={artifact} className="text-sm text-muted-foreground leading-relaxed">
                      {artifact}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-sm text-muted-foreground">
                  No obvious documentation gaps were detected in the current case data.
                </div>
              )}
            </div>

            <div className="rounded border border-border/60 bg-card p-4">
              <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground/55 mb-3">
                Latest Agent Notes
              </div>
              {selected.run?.logs.length ? (
                <div className="space-y-2">
                  {[...selected.run.logs].slice(-4).reverse().map((log) => (
                    <div key={log} className="text-sm text-muted-foreground leading-relaxed">
                      {log}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-sm text-muted-foreground">
                  No agent log output is attached to this case yet.
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Action footer */}
      <div className="border-t border-border px-5 py-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground/55 mb-1">
              Stage Reviewer Decision
            </div>
            <div className="text-xs text-muted-foreground">
              Actions are staged locally in the UI so the current backend contract remains unchanged.
            </div>
          </div>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Reviewer actions">
            <button
              onClick={() => onStageAction('approve')}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded border border-success/30 bg-success/10 text-success text-xs font-semibold uppercase tracking-[0.14em] hover:bg-success/20 hover:border-success/50 active:scale-[0.97] transition-all duration-150"
            >
              Stage Approval
            </button>
            <button
              onClick={() => onStageAction('request_info')}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded border border-warning/30 bg-warning/10 text-warning text-xs font-semibold uppercase tracking-[0.14em] hover:bg-warning/20 hover:border-warning/50 active:scale-[0.97] transition-all duration-150"
            >
              Request Docs
            </button>
            <button
              onClick={() => onStageAction('escalate')}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded border border-destructive/30 bg-destructive/10 text-destructive text-xs font-semibold uppercase tracking-[0.14em] hover:bg-destructive/20 hover:border-destructive/50 active:scale-[0.97] transition-all duration-150"
            >
              Escalate
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
