import { AgentRun, EligibilityResult, PARequest, Patient } from './types';

export interface LiveNotification {
  id: string;
  title: string;
  message: string;
  timestamp: string;
  type: 'info' | 'warning' | 'success' | 'error';
  priority: 'low' | 'medium' | 'high';
}

export type ReviewPriority = 'low' | 'medium' | 'high';
export type ReviewRecommendation = 'approve' | 'request_info' | 'escalate' | 'monitor';

export interface ReviewQueueItem {
  request: PARequest;
  patient?: Patient;
  run?: AgentRun;
  confidenceScore: number;
  reviewPriority: ReviewPriority;
  recommendedAction: ReviewRecommendation;
  reasonSummary: string;
  reasons: string[];
  evidence: string[];
  missingArtifacts: string[];
  agingHours: number;
  requiresHumanReview: boolean;
}

function toTimestamp(value?: string): number {
  const parsed = value ? new Date(value).getTime() : Number.NaN;
  return Number.isFinite(parsed) ? parsed : 0;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

function getAgingHours(timestamp: string): number {
  const parsed = new Date(timestamp).getTime();
  if (!Number.isFinite(parsed)) return 0;
  return Math.max((Date.now() - parsed) / (1000 * 60 * 60), 0);
}

function matchesAnyLog(run: AgentRun | undefined, pattern: RegExp): boolean {
  return !!run?.logs.some((log) => pattern.test(log));
}

export function getAgentTypeLabel(type: AgentRun['type']): string {
  if (type === 'eligibility_check') return 'Eligibility Check';
  if (type === 'pa_submission') return 'PA Submission';
  if (type === 'status_check') return 'Status Check';
  return type;
}

export function getPrimaryProvider(patients: Patient[]): {
  providerName?: string;
  practiceName?: string;
  providerNpi?: string;
} {
  const counts = new Map<string, { count: number; providerName?: string; practiceName?: string; providerNpi?: string }>();

  for (const patient of patients) {
    const key = patient.providerName || patient.practiceName || patient.providerNpi;
    if (!key) continue;
    const existing = counts.get(key);
    counts.set(key, {
      count: (existing?.count || 0) + 1,
      providerName: patient.providerName || existing?.providerName,
      practiceName: patient.practiceName || existing?.practiceName,
      providerNpi: patient.providerNpi || existing?.providerNpi,
    });
  }

  const top = [...counts.values()].sort((a, b) => b.count - a.count)[0];
  return top || {};
}

export function getInitials(value?: string): string {
  if (!value) return 'PF';

  const letters = value
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .filter(Boolean)
    .join('');

  return letters || value.slice(0, 2).toUpperCase();
}

export function getReviewRecommendationLabel(recommendation: ReviewRecommendation): string {
  if (recommendation === 'approve') return 'Approve For Submission';
  if (recommendation === 'request_info') return 'Request Supporting Docs';
  if (recommendation === 'escalate') return 'Escalate To Specialist';
  return 'Monitor Automation';
}

export function deriveReviewQueueItem(params: {
  request: PARequest;
  patient?: Patient;
  run?: AgentRun;
}): ReviewQueueItem {
  const { request, patient, run } = params;
  const agingHours = getAgingHours(request.lastUpdated);
  const backendConfidence = request.confidenceScore;
  const flaggedReviewFields = request.reviewFields?.filter((field) => field.hitlRequired) || [];

  const statusBaseScore: Record<PARequest['status'], number> = {
    approved: 93,
    submitting: 80,
    checking_eligibility: 76,
    generating_request: 71,
    pending: 66,
    more_info_needed: 43,
    denied: 28,
  };

  let confidenceScore = statusBaseScore[request.status];

  if (request.approvalCode) confidenceScore += 6;
  if (request.procedureCode) confidenceScore += 4;
  else confidenceScore -= 8;
  if (patient?.memberId) confidenceScore += 2;
  else confidenceScore -= 8;
  if (patient?.providerNpi) confidenceScore += 2;
  else confidenceScore -= 5;
  if (patient?.planName) confidenceScore += 2;
  else confidenceScore -= 4;
  if (run?.status === 'completed') confidenceScore += 5;
  if (run?.status === 'failed') confidenceScore -= 16;
  if (matchesAnyLog(run, /error|fail|retry|timeout/i)) confidenceScore -= 12;
  if (matchesAnyLog(run, /success|submitted|approved|completed/i)) confidenceScore += 4;
  if (request.denialReason) confidenceScore -= 18;
  if (agingHours > 8 && request.status !== 'approved') confidenceScore -= 6;
  if (agingHours > 24 && request.status !== 'approved') confidenceScore -= 8;

  confidenceScore = clamp(Math.round(confidenceScore), 18, 98);
  if (typeof backendConfidence === 'number' && Number.isFinite(backendConfidence)) {
    confidenceScore = clamp(Math.round(backendConfidence), 0, 100);
  }

  const reasons: string[] = [];
  if (flaggedReviewFields.length > 0) {
    reasons.push(
      `Backend review flagged ${flaggedReviewFields.length} field${flaggedReviewFields.length === 1 ? '' : 's'} for manual validation.`
    );
  }
  if (request.status === 'denied') {
    reasons.push(
      request.denialReason
        ? `Payer denial requires specialist review: ${request.denialReason}`
        : 'Payer returned a denial that should be reviewed before resubmission.'
    );
  }
  if (request.status === 'more_info_needed') {
    reasons.push('The payer requested additional documentation before the case can proceed.');
  }
  if (run?.status === 'failed') {
    reasons.push('The latest automation run failed and needs a human decision before retrying.');
  } else if (matchesAnyLog(run, /error|fail|retry|timeout/i)) {
    reasons.push('Automation logs show instability or incomplete data capture.');
  }
  if (agingHours > 24 && request.status !== 'approved' && request.status !== 'denied') {
    reasons.push(`The case has been waiting ${Math.round(agingHours)} hours since the last update.`);
  }
  if (!patient?.providerNpi) {
    reasons.push('Rendering provider details are incomplete in the current chart snapshot.');
  }
  if (!patient?.planName) {
    reasons.push('Plan-level coverage detail is missing from the patient record.');
  }
  if (!request.procedureCode) {
    reasons.push('Procedure or diagnosis coding is incomplete for reviewer sign-off.');
  }
  if (reasons.length === 0) {
    reasons.push(
      confidenceScore >= 85
        ? 'Automation captured the expected coverage and submission signals.'
        : 'This case should be reviewed before advancing to the next workflow step.'
    );
  }

  const missingArtifacts = [
    request.status === 'more_info_needed' ? 'Supporting chart notes or clinical attachments' : null,
    request.denialReason && /step/i.test(request.denialReason) ? 'Step-therapy or treatment history' : null,
    !patient?.planName ? 'Plan benefit details' : null,
    !patient?.providerNpi ? 'Rendering provider NPI / service location' : null,
    !request.procedureCode ? 'Procedure and diagnosis coding' : null,
    run?.status === 'failed' ? 'Clean rerun after failed automation' : null,
    ...flaggedReviewFields.map((field) => field.fieldName),
  ].filter(Boolean) as string[];

  const evidence = [
    patient?.insuranceProvider ? `${patient.insuranceProvider} coverage on file` : null,
    patient?.planName ? `Plan: ${patient.planName}` : null,
    patient?.memberId ? `Member ID ${patient.memberId}` : null,
    patient?.providerName ? `Ordering provider ${patient.providerName}` : null,
    request.approvalCode ? `Approval code ${request.approvalCode}` : null,
    request.policyRulesRef ? `Policy rules ${request.policyRulesRef}` : null,
    run ? `${getAgentTypeLabel(run.type)} ${run.status}` : null,
    run?.logs[run.logs.length - 1] ? run.logs[run.logs.length - 1] : null,
    ...flaggedReviewFields.slice(0, 3).map((field) => `${field.fieldName} ${Math.round(field.confidence * 100)}%`),
  ].filter(Boolean) as string[];

  let recommendedAction: ReviewRecommendation = 'monitor';
  if (request.status === 'denied' || run?.status === 'failed' || confidenceScore < 55) {
    recommendedAction = 'escalate';
  } else if (
    request.status === 'more_info_needed' ||
    (missingArtifacts.length > 0 && confidenceScore < 72)
  ) {
    recommendedAction = 'request_info';
  } else if (
    confidenceScore >= 84 &&
    ['pending', 'checking_eligibility', 'generating_request', 'submitting'].includes(request.status)
  ) {
    recommendedAction = 'approve';
  }

  let reviewPriority: ReviewPriority = 'low';
  if (
    request.status === 'denied' ||
    run?.status === 'failed' ||
    agingHours > 24 ||
    confidenceScore < 55
  ) {
    reviewPriority = 'high';
  } else if (
    request.status === 'more_info_needed' ||
    agingHours > 8 ||
    confidenceScore < 72
  ) {
    reviewPriority = 'medium';
  }

  const requiresHumanReview =
    typeof request.requiresHumanReview === 'boolean'
      ? request.requiresHumanReview
      : request.status === 'denied' ||
        request.status === 'more_info_needed' ||
        run?.status === 'failed' ||
        agingHours > 12 ||
        confidenceScore < 78;

  return {
    request,
    patient,
    run,
    confidenceScore,
    reviewPriority,
    recommendedAction,
    reasonSummary: reasons[0],
    reasons,
    evidence,
    missingArtifacts,
    agingHours,
    requiresHumanReview,
  };
}

export function buildReviewQueue(params: {
  requests: PARequest[];
  patients: Patient[];
  agentRuns: AgentRun[];
}): ReviewQueueItem[] {
  const patientById = new Map(params.patients.map((patient) => [patient.id, patient]));
  const latestRunByPatient = new Map<string, AgentRun>();

  for (const run of [...params.agentRuns].sort((a, b) => toTimestamp(b.completedAt || b.startedAt) - toTimestamp(a.completedAt || a.startedAt))) {
    if (!latestRunByPatient.has(run.patientId)) {
      latestRunByPatient.set(run.patientId, run);
    }
  }

  const priorityWeight: Record<ReviewPriority, number> = {
    high: 3,
    medium: 2,
    low: 1,
  };

  return params.requests
    .map((request) =>
      deriveReviewQueueItem({
        request,
        patient: patientById.get(request.patientId),
        run: latestRunByPatient.get(request.patientId),
      })
    )
    .sort((a, b) => {
      if (priorityWeight[a.reviewPriority] !== priorityWeight[b.reviewPriority]) {
        return priorityWeight[b.reviewPriority] - priorityWeight[a.reviewPriority];
      }
      if (a.confidenceScore !== b.confidenceScore) {
        return a.confidenceScore - b.confidenceScore;
      }
      return toTimestamp(b.request.lastUpdated) - toTimestamp(a.request.lastUpdated);
    });
}

export function buildLiveNotifications(params: {
  paRequests: PARequest[];
  agentRuns: AgentRun[];
  eligibilityResults: EligibilityResult[];
}): LiveNotification[] {
  const paNotifications = params.paRequests.slice(0, 8).map((request): LiveNotification => ({
    id: `pa-${request.id}-${request.status}`,
    title:
      request.status === 'approved'
        ? 'PA APPROVED'
        : request.status === 'denied'
        ? 'PA DENIED'
        : request.status === 'more_info_needed'
        ? 'MORE INFO NEEDED'
        : 'PA IN FLIGHT',
    message: `${request.patientName} · ${request.procedureName || request.procedureCode || 'Prior authorization request'}`,
    timestamp: request.lastUpdated || request.submittedAt || new Date().toISOString(),
    type:
      request.status === 'approved'
        ? 'success'
        : request.status === 'denied'
        ? 'error'
        : request.status === 'more_info_needed'
        ? 'warning'
        : 'info',
    priority:
      request.status === 'denied' || request.status === 'more_info_needed'
        ? 'high'
        : request.status === 'approved'
        ? 'medium'
        : 'low',
  }));

  const runNotifications = params.agentRuns.slice(0, 8).map((run): LiveNotification => ({
    id: `run-${run.id}-${run.status}`,
    title: `${getAgentTypeLabel(run.type).toUpperCase()} ${run.status === 'running' ? 'RUNNING' : run.status === 'completed' ? 'COMPLETED' : 'FAILED'}`,
    message: `${run.patientName} · ${run.logs[run.logs.length - 1] || 'No log output yet'}`,
    timestamp: run.completedAt || run.startedAt,
    type: run.status === 'completed' ? 'success' : run.status === 'failed' ? 'error' : 'info',
    priority: run.status === 'failed' ? 'high' : run.status === 'running' ? 'high' : 'medium',
  }));

  const eligibilityNotifications = params.eligibilityResults.slice(0, 6).map((result): LiveNotification => ({
    id: `eligibility-${result.id}`,
    title: result.isEligible ? 'ELIGIBILITY VERIFIED' : 'ELIGIBILITY ISSUE',
    message: `${result.patientName} · ${result.insuranceProvider}`,
    timestamp: result.checkDate,
    type: result.isEligible ? 'info' : 'warning',
    priority: result.isEligible ? 'low' : 'medium',
  }));

  return [...paNotifications, ...runNotifications, ...eligibilityNotifications]
    .sort((a, b) => {
      // Pin actively running agents to top
      const aRunning = a.id.startsWith('run-') && a.title.includes('RUNNING') ? 1 : 0;
      const bRunning = b.id.startsWith('run-') && b.title.includes('RUNNING') ? 1 : 0;
      if (aRunning !== bRunning) return bRunning - aRunning;
      return toTimestamp(b.timestamp) - toTimestamp(a.timestamp);
    })
    .slice(0, 24);
}
