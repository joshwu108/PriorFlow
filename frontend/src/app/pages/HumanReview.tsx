import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { toast } from 'sonner';
import { usePADashboardContext } from '../../lib/hooks';
import {
  buildReviewQueue,
  getReviewRecommendationLabel,
  ReviewRecommendation,
} from '../../lib/dashboard';
import { ReviewMetricsGrid } from '../components/ReviewMetricsGrid';
import { ReviewQueueList } from '../components/ReviewQueueList';
import { ReviewCaseDetail } from '../components/ReviewCaseDetail';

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

  // Derived metrics
  const averageConfidence =
    reviewQueue.length > 0
      ? Math.round(reviewQueue.reduce((sum, item) => sum + item.confidenceScore, 0) / reviewQueue.length)
      : 0;
  const highPriorityCount = reviewQueue.filter((item) => item.reviewPriority === 'high').length;
  const requestInfoCount = reviewQueue.filter((item) => item.recommendedAction === 'request_info').length;
  const stagedCount = Object.keys(stagedActions).length;

  const metricCards = [
    {
      label: 'REVIEW QUEUE',
      value: reviewQueue.length,
      sub: highPriorityCount > 0 ? `${highPriorityCount} high-priority cases` : 'No high-priority escalations',
      alert: highPriorityCount > 0,
    },
    {
      label: 'AVG CONFIDENCE',
      value: `${averageConfidence}%`,
      sub:
        reviewQueue.length > 0
          ? 'derived from workflow, coding, and agent signal quality'
          : 'No cases currently routed to review',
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
  ];

  const handleRefresh = async () => {
    setRefreshing(true);
    await dashboard.refreshData();
    setRefreshing(false);
  };

  const stageAction = (action: ReviewRecommendation) => {
    if (!selected) return;
    setStagedActions((current) => ({ ...current, [selected.request.id]: action }));
    toast.success(`${getReviewRecommendationLabel(action)} staged for ${selected.request.patientName}`);
  };

  return (
    <div className="flex flex-col relative w-full min-h-full">
      <div className="h-3 bg-muted shrink-0" />
      <div className="flex-1 flex flex-col gap-4 px-3 lg:px-5 pb-4 bg-background min-h-0">
        <ReviewMetricsGrid cards={metricCards} />

        <div className="grid flex-1 min-h-0 gap-4 xl:grid-cols-[22rem_minmax(0,1fr)]">
          <ReviewQueueList
            queue={reviewQueue}
            selectedId={selectedId}
            onSelect={setSelectedId}
            stagedActions={stagedActions}
            loading={dashboard.loading}
            refreshing={refreshing}
            isLive={dashboard.isLive}
            onRefresh={handleRefresh}
          />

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
                  <ReviewCaseDetail
                    selected={selected}
                    stagedAction={stagedActions[selected.request.id]}
                    onStageAction={stageAction}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>
    </div>
  );
}
