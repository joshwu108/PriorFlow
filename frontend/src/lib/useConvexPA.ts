/**
 * Safe Convex subscription hook for PA request real-time updates.
 *
 * When VITE_CONVEX_URL is set, subscribes to `paRequests.list` via Convex
 * and pushes status changes instantly (no polling delay). Falls back to
 * returning `undefined` when Convex is not configured.
 *
 * NOTE: `isConvexEnabled()` is determined at module-load time from an env var
 * and never changes during the app lifecycle, so the conditional hook call
 * below is safe — the call count is stable across renders.
 */

import { useQuery } from 'convex/react';
import { api } from '@convex/_generated/api';
import { isConvexEnabled } from './convex';

export interface ConvexPARecord {
  _id: string;
  mrn: string;
  portal: string;
  status: string;
  confidenceScore?: number;
  requiresHumanReview?: boolean;
  reviewFields?: Array<{
    fieldName: string;
    sourceKey: string;
    value: string;
    llmCertainty: number;
    semanticSimilarity: number;
    historicalAccuracy: number;
    confidence: number;
    hitlRequired: boolean;
  }>;
  updatedAt: number;
}

export interface ConvexPAResult {
  /** Raw Convex documents — undefined while loading or when Convex is off */
  data: ConvexPARecord[] | undefined;
  /** True once the first real-time snapshot has arrived */
  isLive: boolean;
}

export function useConvexPARequests(): ConvexPAResult {
  if (!isConvexEnabled()) {
    return { data: undefined, isLive: false };
  }

  // eslint-disable-next-line react-hooks/rules-of-hooks
  const data = useQuery(api.paRequests.list) as ConvexPARecord[] | undefined;

  return { data, isLive: data !== undefined };
}
