import { Check, Clock, Info, X } from 'lucide-react';
import { PARequest, PAStatus } from '../../lib/types';

const PIPELINE_STAGES = [
  { roman: 'I', id: 'intake', label: 'INTAKE', sub: 'Request Received', statuses: ['pending'] as PAStatus[] },
  { roman: 'II', id: 'eligibility', label: 'ELIGIBILITY', sub: 'Insurance Verified', statuses: ['checking_eligibility'] as PAStatus[] },
  { roman: 'III', id: 'drafting', label: 'AI DRAFTING', sub: 'PA Generation', statuses: ['generating_request'] as PAStatus[] },
  { roman: 'IV', id: 'submission', label: 'SUBMITTED', sub: 'Sent to Payer', statuses: ['submitting'] as PAStatus[] },
  { roman: 'V', id: 'decision', label: 'DECISION', sub: 'Final Determination', statuses: ['approved', 'denied', 'more_info_needed'] as PAStatus[] },
];

function relativeTime(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const minutes = Math.floor(diff / 60000);
  const hours = Math.floor(diff / 3600000);
  const days = Math.floor(diff / 86400000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes}m`;
  if (hours < 24) return `${hours}h ${minutes % 60}m`;
  return `${days}d ${hours % 24}h`;
}

function FlowConnector({ active, throughput }: { active: boolean; throughput: number }) {
  return (
    <div className="flex-none flex flex-col items-center justify-start w-12 pt-10 gap-1">
      <div className="relative w-full flex items-center">
        <svg width="48" height="24" viewBox="0 0 48 24" fill="none" className="overflow-visible w-full">
          <line x1="0" y1="12" x2="48" y2="12" stroke="var(--border)" strokeWidth="1.5" strokeDasharray={active ? 'none' : '4 3'} />
          {active && (
            <>
              <circle r="3" cy="12" fill="var(--foreground)" opacity="0">
                <animateTransform attributeName="transform" type="translate" values="-6,0;54,0" dur="2s" repeatCount="indefinite" begin="0s" />
                <animate attributeName="opacity" values="0;0.6;0.6;0" dur="2s" repeatCount="indefinite" begin="0s" />
              </circle>
              <circle r="3" cy="12" fill="var(--foreground)" opacity="0">
                <animateTransform attributeName="transform" type="translate" values="-6,0;54,0" dur="2s" repeatCount="indefinite" begin="1s" />
                <animate attributeName="opacity" values="0;0.6;0.6;0" dur="2s" repeatCount="indefinite" begin="1s" />
              </circle>
            </>
          )}
          <polyline points="42,8 48,12 42,16" stroke="var(--border)" strokeWidth="1.5" fill="none" />
        </svg>
      </div>
      {throughput > 0 && (
        <span className="text-[9px] text-muted-foreground/50 tracking-wider">{throughput} total</span>
      )}
    </div>
  );
}

function PipelineStage({
  stage,
  requests,
  isDecision,
  decisionRequests,
  maxInStage,
}: {
  stage: typeof PIPELINE_STAGES[0];
  requests: PARequest[];
  isDecision: boolean;
  decisionRequests?: PARequest[];
  maxInStage: number;
}) {
  const sortedRequests = [...requests].sort(
    (a, b) => new Date(b.lastUpdated).getTime() - new Date(a.lastUpdated).getTime()
  );
  const displayRequests = isDecision ? (decisionRequests ?? []) : sortedRequests;
  const count = displayRequests.length;
  const active = count > 0;

  const oldest = displayRequests.length > 0
    ? displayRequests.reduce((prev, curr) =>
        new Date(curr.lastUpdated) < new Date(prev.lastUpdated) ? curr : prev
      )
    : null;

  const fillPct = maxInStage > 0 ? Math.round((count / maxInStage) * 100) : 0;

  const approved = decisionRequests?.filter((request) => request.status === 'approved').length ?? 0;
  const denied = decisionRequests?.filter((request) => request.status === 'denied').length ?? 0;
  const moreInfo = decisionRequests?.filter((request) => request.status === 'more_info_needed').length ?? 0;

  return (
    <div
      className={`flex-1 min-w-0 flex flex-col rounded border transition-all ${
        active ? 'border-border bg-card' : 'border-border/35 bg-card/40'
      }`}
    >
      <div className={`px-3 py-3 border-b min-h-[64px] flex flex-col justify-center ${active ? 'border-border' : 'border-border/30'}`}>
        <div className="text-[10px] text-muted-foreground/60 tracking-[0.18em] mb-1 uppercase truncate">
          {stage.roman} — {stage.sub}
        </div>
        <div className={`text-sm font-semibold tracking-widest uppercase ${active ? 'text-foreground' : 'text-muted-foreground/30'}`}>
          {stage.label}
        </div>
      </div>

      <div className="px-3 pt-3 pb-3">
        <div
          className={`text-6xl font-bold tabular-nums leading-none mb-3 ${active ? 'text-foreground' : 'text-muted-foreground/18'}`}
          style={{ fontFamily: '"Playfair Display", serif' }}
        >
          {count}
        </div>
        {oldest && (
          <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground/55 mb-3">
            <Clock className="size-3 flex-none" />
            oldest: {relativeTime(oldest.lastUpdated)} in queue
          </div>
        )}

        <div className="h-1.5 rounded-full bg-border/50 overflow-hidden mb-5">
          <div
            className="h-full rounded-full bg-foreground/40 transition-all duration-500"
            style={{ width: `${fillPct}%` }}
          />
        </div>

        {isDecision ? (
          <div className="flex flex-col gap-1">
            {approved > 0 && (
              <div className="flex items-center gap-2.5">
                <Check className="size-4 flex-none text-success" />
                <span className="text-base font-bold tabular-nums text-success">{approved}</span>
                <span className="text-xs text-muted-foreground uppercase tracking-wider">approved</span>
              </div>
            )}
            {denied > 0 && (
              <div className="flex items-center gap-2.5">
                <X className="size-4 flex-none text-destructive" />
                <span className="text-base font-bold tabular-nums text-destructive">{denied}</span>
                <span className="text-xs text-muted-foreground uppercase tracking-wider">denied</span>
              </div>
            )}
            {moreInfo > 0 && (
              <div className="flex items-center gap-2.5">
                <Info className="size-4 flex-none text-warning" />
                <span className="text-base font-bold tabular-nums text-warning">{moreInfo}</span>
                <span className="text-xs text-muted-foreground uppercase tracking-wider">info needed</span>
              </div>
            )}
            {count === 0 && (
              <span className="text-[10px] text-muted-foreground/25 uppercase tracking-widest">No determinations</span>
            )}
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {sortedRequests.slice(0, 3).map((request) => (
              <div
                key={request.id}
                className="flex flex-col gap-0.5 px-2 py-2 rounded border border-border/60 bg-accent/40 min-w-0 cursor-pointer hover:bg-accent transition-colors"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className={`size-2 rounded-full flex-none shrink-0 ${
                      request.status === 'pending' ? 'bg-warning animate-pulse' : 'bg-foreground/60 animate-pulse'
                    }`}
                  />
                  <span className="text-sm font-semibold truncate leading-tight">{request.patientName}</span>
                </div>
                <div className="pl-4 text-[11px] text-muted-foreground/70 truncate">
                  {request.procedureCode} · {request.procedureName.split(' ').slice(0, 3).join(' ')}
                </div>
              </div>
            ))}
            {sortedRequests.length > 3 && (
              <div className="text-xs text-muted-foreground/45 px-3 tracking-wider">
                +{sortedRequests.length - 3} more in queue
              </div>
            )}
            {sortedRequests.length === 0 && (
              <span className="text-[10px] text-muted-foreground/25 uppercase tracking-widest">Queue empty</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function WorkflowBoard({ requests }: { requests: PARequest[] }) {
  const stageData = PIPELINE_STAGES.map((stage) => ({
    ...stage,
    requests: requests.filter((request) => stage.statuses.includes(request.status)),
  }));

  const decisionRequests = requests.filter((request) =>
    ['approved', 'denied', 'more_info_needed'].includes(request.status)
  );

  const inFlightCount = requests.filter((request) =>
    ['pending', 'checking_eligibility', 'generating_request', 'submitting'].includes(request.status)
  ).length;

  const maxInStage = Math.max(
    ...stageData.map((stage) => (stage.id === 'decision' ? decisionRequests.length : stage.requests.length)),
    1
  );

  const cumulativeThrough = stageData.map((_, index) =>
    requests.filter((request) => {
      const stageOrder = ['intake', 'eligibility', 'drafting', 'submission', 'decision'];
      const requestStageIdx = stageOrder.findIndex((stageId) =>
        stageData.find((stage) => stage.id === stageId)?.statuses.includes(request.status)
      );
      return requestStageIdx > index;
    }).length
  );

  return (
    <div className="rounded border border-border bg-card overflow-hidden">
      <div className="flex items-center justify-between px-6 py-4 border-b border-border">
        <div className="flex items-center gap-3">
          <span className="inline-block size-2 bg-foreground rounded-sm rotate-45" />
          <span className="text-sm font-semibold uppercase tracking-widest">
            Prior Authorization Pipeline
          </span>
          <span className="text-xs text-muted-foreground/40 uppercase tracking-wider">
            — Live Agent Workflow
          </span>
        </div>
        <div className="flex items-center gap-4">
          {inFlightCount > 0 && (
            <span className="flex items-center gap-2 text-xs text-foreground/70">
              <span className="size-2 rounded-full bg-foreground/70 animate-pulse inline-block" />
              {inFlightCount} active
            </span>
          )}
          <span className="text-[10px] text-muted-foreground/40">
            {requests.length} total requests
          </span>
        </div>
      </div>

      <div className="p-6 flex items-stretch gap-0 overflow-x-auto">
        {stageData.map((stage, index) => {
          const isDecision = stage.id === 'decision';
          const hasNext = index < stageData.length - 1;
          const active = (isDecision ? decisionRequests.length : stage.requests.length) > 0;
          const nextActive = hasNext && (
            isDecision ? false : stageData[index + 1].requests.length > 0 || decisionRequests.length > 0
          );

          return (
            <div key={stage.id} className="flex items-stretch flex-1 min-w-[12rem]">
              <PipelineStage
                stage={stage}
                requests={stage.requests}
                isDecision={isDecision}
                decisionRequests={isDecision ? decisionRequests : undefined}
                maxInStage={maxInStage}
              />
              {hasNext && (
                <FlowConnector
                  active={active || nextActive}
                  throughput={cumulativeThrough[index]}
                />
              )}
            </div>
          );
        })}
      </div>

      <div className="px-5 pb-5">
        <div className="border border-border/50 rounded px-4 py-3 bg-accent/30 flex items-center gap-6">
          <span className="text-[10px] uppercase tracking-widest text-muted-foreground/50">Pipeline summary</span>
          <div className="flex-1 flex items-center gap-2 overflow-x-auto">
            {stageData.map((stage, index) => {
              const count = stage.id === 'decision' ? decisionRequests.length : stage.requests.length;
              const pct = requests.length > 0 ? (count / requests.length) * 100 : 0;
              return (
                <div key={stage.id} className="flex items-center gap-1.5 shrink-0">
                  <div className="text-[9px] text-muted-foreground/45 uppercase">{stage.roman}</div>
                  <div className="h-1.5 rounded-full bg-border min-w-[2rem] overflow-hidden" style={{ width: `${Math.max(pct, 4)}px`, minWidth: '2rem' }}>
                    <div className="h-full bg-foreground/50 rounded-full" style={{ width: `${pct > 0 ? 100 : 0}%` }} />
                  </div>
                  <div className="text-[9px] text-muted-foreground/55 tabular-nums">{count}</div>
                  {index < stageData.length - 1 && <span className="text-muted-foreground/25 text-xs">·</span>}
                </div>
              );
            })}
          </div>
          <span className="text-[10px] text-muted-foreground/50 tabular-nums">{requests.length} total</span>
        </div>
      </div>
    </div>
  );
}
