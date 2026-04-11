import { formatDistanceToNow } from 'date-fns';
import { CheckCircle2, ChevronRight, RefreshCw, ShieldAlert } from 'lucide-react';
import {
  getReviewRecommendationLabel,
  ReviewPriority,
  ReviewQueueItem,
  ReviewRecommendation,
} from '../../lib/dashboard';
import { LiveIndicator } from './LiveIndicator';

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

interface ReviewQueueListProps {
  queue: ReviewQueueItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  stagedActions: Record<string, ReviewRecommendation>;
  loading: boolean;
  refreshing: boolean;
  isLive: boolean;
  onRefresh: () => void;
}

export function ReviewQueueList({
  queue,
  selectedId,
  onSelect,
  stagedActions,
  loading,
  refreshing,
  isLive,
  onRefresh,
}: ReviewQueueListProps) {
  return (
    <div className="flex min-h-0 flex-col rounded border border-border bg-card overflow-hidden">
      <div className="flex items-center justify-between px-5 py-3.5 border-b border-border">
        <div className="flex items-center gap-2.5">
          <ShieldAlert className="size-4 text-warning" />
          <span className="text-sm font-semibold uppercase tracking-widest">Human Review Queue</span>
          <LiveIndicator isLive={isLive} />
        </div>
        <button
          onClick={onRefresh}
          disabled={refreshing}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-[10px] tracking-[0.12em] uppercase border border-border rounded text-muted-foreground hover:text-foreground disabled:opacity-40"
          aria-label="Refresh review queue"
        >
          <RefreshCw className={`size-3 ${refreshing ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="px-5 py-2 border-b border-border/50 text-[10px] uppercase tracking-[0.14em] text-muted-foreground/45">
        {queue.length} case{queue.length !== 1 ? 's' : ''} require{queue.length === 1 ? 's' : ''} a reviewer
      </div>

      {loading ? (
        <div className="divide-y divide-border">
          {Array.from({ length: 5 }, (_, i) => (
            <div key={i} className="px-5 py-4 space-y-2">
              <div className="h-4 w-2/3 rounded bg-muted animate-pulse" />
              <div className="h-3 w-full rounded bg-muted animate-pulse" />
            </div>
          ))}
        </div>
      ) : queue.length === 0 ? (
        <div className="flex-1 flex items-center justify-center px-8 text-center">
          <div>
            <CheckCircle2 className="size-6 text-success mx-auto mb-3" />
            <p className="text-sm text-foreground">No cases currently need manual review</p>
            <p className="text-xs text-muted-foreground mt-1">
              Automation is carrying the active queue without reviewer intervention.
            </p>
          </div>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto divide-y divide-border" role="listbox" aria-label="Review cases">
          {queue.map((item) => {
            const stagedAction = stagedActions[item.request.id];
            const isSelected = selectedId === item.request.id;
            return (
              <button
                key={item.request.id}
                onClick={() => onSelect(item.request.id)}
                role="option"
                aria-selected={isSelected}
                className={`w-full text-left px-5 py-4 transition-colors ${
                  isSelected ? 'bg-accent/50' : 'hover:bg-accent/25'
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
                    aria-label={`${item.reviewPriority} priority`}
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-semibold truncate">{item.request.patientName}</span>
                      <span
                        className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${statusClasses(item.request.status)}`}
                      >
                        {item.request.status.replaceAll('_', ' ')}
                      </span>
                      <span
                        className={`inline-flex items-center px-2 py-0.5 text-[10px] uppercase tracking-wide border rounded font-semibold ${priorityClasses(item.reviewPriority)}`}
                      >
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
                      <span aria-hidden>·</span>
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
                      <span className="text-[9px] uppercase tracking-[0.14em] text-success">staged</span>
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
  );
}
