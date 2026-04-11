import { useEffect, useMemo, useState } from 'react';
import { formatDistanceToNow } from 'date-fns';
import { AnimatePresence, motion } from 'motion/react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  ClipboardList,
  FileWarning,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { toast } from 'sonner';
import { ConfidenceMeter } from '../components/ConfidenceMeter';
import { StatusTimeline } from '../components/StatusTimeline';
import { usePADashboardContext } from '../../lib/hooks';
import {
  buildReviewQueue,
  getReviewRecommendationLabel,
  ReviewPriority,
  ReviewQueueItem,
  ReviewRecommendation,
} from '../../lib/dashboard';

function priorityClasses(priority: ReviewPriority) {
  if (priority === 'high') {
    return 'bg-destructive/10 text-destructive border-destructive/25';
  }

  if (priority === 'medium') {
    return 'bg-warning/10 text-warning border-warning/25';
  }

  return 'bg-primary/10 text-primary border-primary/20';
}

function statusClasses(status: ReviewQueueItem['request']['status']) {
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

export function HumanReview() {
  const dashboard = usePADashboardContext();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [stagedActions, setStagedActions] = useState<Record<string, ReviewRecommendation>>({});

  const reviewQueue = useMemo(
    () =>
      buildReviewQueue({
        requests: dashboard.paRequests,
        patients: dashboard.patients,
        agentRuns: dashboard.agentRuns,
      }).filter((item) => item.requiresHumanReview),
    [dashboard.agentRuns, dashboard.paRequests, dashboard.patients]
  );

  useEffect(() => {
    if (reviewQueue.length === 0) {
      setSelectedId(null);
      return;
    }

    if (!selectedId || !reviewQueue.some((item) => item.request.id === selectedId)) {
      setSelectedId(reviewQueue[0].request.id);
    }
  }, [reviewQueue, selectedId]);

  const selected = useMemo(
    () => reviewQueue.find((item) => item.request.id === selectedId) ?? null,
    [reviewQueue, selectedId]
  );

  const averageConfidence = reviewQueue.length > 0
    ? Math.round(reviewQueue.reduce((sum, item) => sum + item.confidenceScore, 0) / reviewQueue.length)
    : 0;
  const highPriorityCount = reviewQueue.filter((item) => item.reviewPriority === 'high').length;
  const requestInfoCount = reviewQueue.filter((item) => item.recommendedAction === 'request_info').length;
  const stagedCount = Object.keys(stagedActions).length;

  const handleRefresh = async () => {
    setRefreshing(true);
    await dashboard.refreshData();
    setRefreshing(false);
  };

  const stageAction = (action: ReviewRecommendation) => {
    if (!selected) return;
    setStagedActions((current) => ({ ...current, [selected.request.id]: action }));
    toast.success(
      `${getReviewRecommendationLabel(action)} staged for ${selected.request.patientName}`
    );
  };

  return (
    <div className="flex flex-col relative w-full min-h-full">
      <div className="h-3 bg-muted shrink-0" />
      <div className="flex-1 flex flex-col gap-4 px-3 lg:px-5 pb-4 bg-background min-h-0">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {[
            {
              label: 'REVIEW QUEUE',
              value: reviewQueue.length,
              sub: highPriorityCount > 0 ? `${highPriorityCount} high-priority cases` : 'No high-priority escalations',
              alert: highPriorityCount > 0,
            },
            {
              label: 'AVG CONFIDENCE',
              value: `${averageConfidence}%`,
              sub: reviewQueue.length > 0 ? 'derived from workflow, coding, and agent signal quality' : 'No cases currently routed to review',
              alert: averageConfidence < 70 && reviewQueue.length > 0,
            },
            {
              label: 'DOC REQUESTS',
              value: requestInfoCount,
              sub: 'cases that need chart attachments or payer support',
              alert: requestInfoCount > 0,
            },
            {
              label: 'STAGED DECISIONS',
              value: stagedCount,
              sub: 'local reviewer handoff state only',
              alert: false,
            },
          ].map((card) => (
            <div key={card.label} className="rounded border border-border bg-card px-6 py-5">
              <div className="text-[10px] tracking-[0.18em] text-muted-foreground/55 uppercase mb-2">{card.label}</div>
              <div
                className={`text-5xl font-bold tabular-nums leading-none mb-2 ${card.alert ? 'text-warning' : 'text-foreground'}`}
              >
                {card.value}
              </div>
              <div className={`text-sm ${card.alert ? 'text-warning/80' : 'text-muted-foreground/55'}`}>
                {card.sub}
              </div>
            </div>
          ))}
        </div>

        <div className="grid flex-1 min-h-0 gap-4 xl:grid-cols-[22rem_minmax(0,1fr)]">
          <div className="flex min-h-0 flex-col rounded border border-border bg-card overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-border">
              <div className="flex items-center gap-2.5">
                <ShieldAlert className="size-4 text-warning" />
                <span className="text-sm font-semibold uppercase tracking-widest">Human Review Queue</span>
              </div>
              <button
                onClick={handleRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-[10px] tracking-[0.12em] uppercase border border-border rounded text-muted-foreground hover:text-foreground disabled:opacity-40"
              >
                <RefreshCw className={`size-3 ${refreshing ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            </div>

            <div className="px-5 py-2 border-b border-border/50 text-[10px] uppercase tracking-[0.14em] text-muted-foreground/45">
              {reviewQueue.length} cases require a reviewer
            </div>

            {dashboard.loading ? (
              <div className="divide-y divide-border">
                {[...Array(5)].map((_, index) => (
                  <div key={index} className="px-5 py-4 space-y-2">
                    <div className="h-4 w-2/3 rounded bg-muted animate-pulse" />
                    <div className="h-3 w-full rounded bg-muted animate-pulse" />
                  </div>
                ))}
              </div>
            ) : reviewQueue.length === 0 ? (
              <div className="flex-1 flex items-center justify-center px-8 text-center">
                <div>
                  <CheckCircle2 className="size-6 text-success mx-auto mb-3" />
                  <p className="text-sm text-foreground">No cases currently need manual review</p>
                  <p className="text-xs text-muted-foreground mt-1">Automation is carrying the active queue without reviewer intervention.</p>
                </div>
              </div>
            ) : (
              <div className="flex-1 overflow-y-auto divide-y divide-border">
                {reviewQueue.map((item) => {
                  const stagedAction = stagedActions[item.request.id];
                  return (
                    <button
                      key={item.request.id}
                      onClick={() => setSelectedId(item.request.id)}
                      className={`w-full text-left px-5 py-4 transition-colors ${
                        selectedId === item.request.id ? 'bg-accent/50' : 'hover:bg-accent/25'
                      }`}
                    >
                      <div className="flex items-start gap-3">
                        <div
                          className={`mt-1.5 size-2 rounded-full ${
                            item.reviewPriority === 'high'
                              ? 'bg-destructive'
                              : item.reviewPriority === 'medium'
                              ? 'bg-warning'
                              : 'bg-primary'
                          }`}
                        />
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="text-sm font-semibold truncate">{item.request.patientName}</span>
                            <span className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${statusClasses(item.request.status)}`}>
                              {item.request.status.replaceAll('_', ' ')}
                            </span>
                            <span className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${priorityClasses(item.reviewPriority)}`}>
                              {item.reviewPriority}
                            </span>
                          </div>
                          <div className="mt-1 text-xs text-muted-foreground truncate">
                            {item.request.procedureName}
                          </div>
                          <div className="mt-2 text-[11px] text-muted-foreground/75 line-clamp-2">
                            {item.reasonSummary}
                          </div>
                          <div className="mt-2 flex items-center gap-2 text-[10px] uppercase tracking-[0.14em] text-muted-foreground/45">
                            <span>{getReviewRecommendationLabel(item.recommendedAction)}</span>
                            <span>•</span>
                            <span>{formatDistanceToNow(new Date(item.request.lastUpdated), { addSuffix: true })}</span>
                          </div>
                        </div>
                        <div className="flex flex-col items-end gap-1 flex-none">
                          <span
                            className={`text-lg font-bold tabular-nums ${
                              item.confidenceScore >= 85
                                ? 'text-success'
                                : item.confidenceScore >= 70
                                ? 'text-primary'
                                : item.confidenceScore >= 55
                                ? 'text-warning'
                                : 'text-destructive'
                            }`}
                          >
                            {item.confidenceScore}%
                          </span>
                          {stagedAction ? (
                            <span className="text-[9px] uppercase tracking-[0.14em] text-success">
                              staged
                            </span>
                          ) : (
                            <ChevronRight className="size-3.5 text-muted-foreground/35" />
                          )}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="flex min-h-0 flex-col rounded border border-border bg-card overflow-hidden">
            <AnimatePresence mode="wait">
            {!selected ? (
              <motion.div
                key="empty"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.15 }}
                className="flex-1 flex items-center justify-center text-sm text-muted-foreground"
              >
                Select a case from the review queue
              </motion.div>
            ) : (
              <motion.div
                key={selected.request.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
                className="flex flex-col flex-1 min-h-0"
              >
                <div className="px-5 py-4 border-b border-border">
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-lg font-bold">{selected.request.patientName}</span>
                        <span className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${statusClasses(selected.request.status)}`}>
                          {selected.request.status.replaceAll('_', ' ')}
                        </span>
                        <span className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${priorityClasses(selected.reviewPriority)}`}>
                          {selected.reviewPriority} priority
                        </span>
                        {stagedActions[selected.request.id] && (
                          <span className="inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold bg-success/10 text-success border-success/25">
                            {getReviewRecommendationLabel(stagedActions[selected.request.id])}
                          </span>
                        )}
                      </div>
                      <div className="mt-1 text-sm text-muted-foreground">
                        {selected.request.procedureName}
                      </div>
                      <div className="mt-2 text-[10px] uppercase tracking-[0.16em] text-muted-foreground/45">
                        Updated {formatDistanceToNow(new Date(selected.request.lastUpdated), { addSuffix: true })} • {selected.patient?.insuranceProvider || 'Insurance pending'}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground/45 mb-1">
                        Recommended Reviewer Action
                      </div>
                      <div className={`text-sm font-semibold ${recommendationAccent(selected.recommendedAction)}`}>
                        {getReviewRecommendationLabel(selected.recommendedAction)}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="flex-1 overflow-y-auto">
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
                            <span className="text-sm text-muted-foreground">No supporting evidence has been synchronized yet.</span>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>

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
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={() => stageAction('approve')}
                        className="inline-flex items-center gap-2 px-3.5 py-2 rounded border border-success/30 bg-success/10 text-success text-xs font-semibold uppercase tracking-[0.14em] hover:bg-success/20 hover:border-success/50 active:scale-[0.97] transition-all duration-150"
                      >
                        Stage Approval
                      </button>
                      <button
                        onClick={() => stageAction('request_info')}
                        className="inline-flex items-center gap-2 px-3.5 py-2 rounded border border-warning/30 bg-warning/10 text-warning text-xs font-semibold uppercase tracking-[0.14em] hover:bg-warning/20 hover:border-warning/50 active:scale-[0.97] transition-all duration-150"
                      >
                        Request Docs
                      </button>
                      <button
                        onClick={() => stageAction('escalate')}
                        className="inline-flex items-center gap-2 px-3.5 py-2 rounded border border-destructive/30 bg-destructive/10 text-destructive text-xs font-semibold uppercase tracking-[0.14em] hover:bg-destructive/20 hover:border-destructive/50 active:scale-[0.97] transition-all duration-150"
                      >
                        Escalate
                      </button>
                    </div>
                  </div>
                </div>
              </motion.div>
            )}
            </AnimatePresence>
          </div>
        </div>
      </div>
    </div>
  );
}
