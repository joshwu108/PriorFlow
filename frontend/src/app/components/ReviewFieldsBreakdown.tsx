import { ShieldAlert } from 'lucide-react';
import type { ReviewField } from '../../lib/types';

interface ReviewFieldsBreakdownProps {
  fields: ReviewField[];
}

function confidenceBar(value: number) {
  const pct = Math.round(value * 100);
  const color =
    pct >= 85
      ? 'bg-success'
      : pct >= 70
      ? 'bg-primary'
      : pct >= 55
      ? 'bg-warning'
      : 'bg-destructive';

  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 rounded-full bg-muted overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-[10px] tabular-nums text-muted-foreground w-8 text-right">{pct}%</span>
    </div>
  );
}

export function ReviewFieldsBreakdown({ fields }: ReviewFieldsBreakdownProps) {
  if (fields.length === 0) return null;

  const hitlFields = fields.filter((f) => f.hitlRequired);
  const passedFields = fields.filter((f) => !f.hitlRequired);

  return (
    <div className="rounded border border-border/60 bg-card overflow-hidden">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-border/60 bg-card">
        <ShieldAlert className="size-4 text-warning" />
        <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground/55">
          Field-Level Confidence
        </span>
        {hitlFields.length > 0 && (
          <span className="ml-auto inline-flex items-center px-2 py-0.5 text-[9px] uppercase tracking-wide border rounded font-semibold bg-warning/10 text-warning border-warning/25">
            {hitlFields.length} flagged
          </span>
        )}
      </div>
      <div className="divide-y divide-border/40">
        {hitlFields.map((field) => (
          <FieldRow key={field.fieldName} field={field} flagged />
        ))}
        {passedFields.map((field) => (
          <FieldRow key={field.fieldName} field={field} flagged={false} />
        ))}
      </div>
    </div>
  );
}

function FieldRow({ field, flagged }: { field: ReviewField; flagged: boolean }) {
  return (
    <div className={`px-4 py-3 ${flagged ? 'bg-warning/5' : ''}`}>
      <div className="flex items-center gap-2 mb-2">
        {flagged && <span className="size-1.5 rounded-full bg-warning flex-none" />}
        <span className="text-xs font-semibold truncate">{field.fieldName}</span>
        <span className="ml-auto text-[10px] text-muted-foreground/50 truncate max-w-[10rem]">
          {field.sourceKey}
        </span>
      </div>
      <div className="text-xs text-muted-foreground mb-2 truncate" title={field.value}>
        {field.value}
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div>
          <div className="text-[9px] uppercase tracking-[0.12em] text-muted-foreground/45 mb-1">LLM</div>
          {confidenceBar(field.llmCertainty)}
        </div>
        <div>
          <div className="text-[9px] uppercase tracking-[0.12em] text-muted-foreground/45 mb-1">Semantic</div>
          {confidenceBar(field.semanticSimilarity)}
        </div>
        <div>
          <div className="text-[9px] uppercase tracking-[0.12em] text-muted-foreground/45 mb-1">Historical</div>
          {confidenceBar(field.historicalAccuracy)}
        </div>
      </div>
    </div>
  );
}
