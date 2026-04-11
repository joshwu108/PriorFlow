// TypeScript types mirroring backend models

export const BACKEND_PA_STATUS_VALUES = [
  'pending',
  'submitted',
  'approved',
  'denied',
  'more_info_needed',
  'cancelled',
] as const;

export type BackendPAStatus = (typeof BACKEND_PA_STATUS_VALUES)[number];

export type PAStatus = 
  | 'pending' 
  | 'checking_eligibility' 
  | 'generating_request' 
  | 'submitting' 
  | 'approved' 
  | 'denied' 
  | 'more_info_needed';

export type AgentStatus = 'running' | 'completed' | 'failed';

export interface Patient {
  id: string;
  name: string;
  dateOfBirth: string;
  memberId: string;
  insuranceProvider: string;
  chartUrl?: string;
  createdAt: string;
  providerName?: string;
  providerNpi?: string;
  practiceName?: string;
  planName?: string;
  procedureCode?: string;
  procedureName?: string;
  medicationName?: string;
}

export interface EligibilityResult {
  id: string;
  patientId: string;
  patientName: string;
  isEligible: boolean;
  coverageDetails?: string;
  checkDate: string;
  insuranceProvider: string;
}

export interface ReviewField {
  fieldName: string;
  sourceKey: string;
  value: string;
  llmCertainty: number;
  semanticSimilarity: number;
  historicalAccuracy: number;
  confidence: number;
  hitlRequired: boolean;
}

export interface PARequest {
  id: string;
  patientId: string;
  patientName: string;
  procedureCode: string;
  procedureName: string;
  status: PAStatus;
  submittedAt?: string;
  lastUpdated: string;
  agentRunId?: string;
  denialReason?: string;
  approvalCode?: string;
  policyRulesRef?: string;
  confidenceScore?: number;
  requiresHumanReview?: boolean;
  reviewFields?: ReviewField[];
  notes?: string;
}

export interface AgentRun {
  id: string;
  type: 'eligibility_check' | 'pa_submission' | 'status_check';
  status: AgentStatus;
  patientId: string;
  patientName: string;
  startedAt: string;
  completedAt?: string;
  logs: string[];
  result?: any;
}

export interface ApiHealth {
  status: 'ok' | 'offline';
  service: string;
  checkedAt: string;
  responseTimeMs?: number;
  apiBase: string;
}

export interface DashboardMetrics {
  totalPatients: number;
  pendingPAs: number;
  approvedPAs: number;
  deniedPAs: number;
  eligibilityChecks: number;
  activeAgents: number;
}
