import { cn } from './ui/utils';

interface ConfidenceMeterProps {
  score: number;
  size?: 'sm' | 'lg';
  label?: string;
  caption?: string;
  className?: string;
}

function getTone(score: number) {
  if (score >= 85) {
    return {
      color: 'var(--success)',
      text: 'text-success',
      track: 'color-mix(in oklch, var(--success) 16%, transparent)',
    };
  }

  if (score >= 70) {
    return {
      color: 'var(--primary)',
      text: 'text-primary',
      track: 'color-mix(in oklch, var(--primary) 16%, transparent)',
    };
  }

  if (score >= 55) {
    return {
      color: 'var(--warning)',
      text: 'text-warning',
      track: 'color-mix(in oklch, var(--warning) 18%, transparent)',
    };
  }

  return {
    color: 'var(--destructive)',
    text: 'text-destructive',
    track: 'color-mix(in oklch, var(--destructive) 18%, transparent)',
  };
}

export function ConfidenceMeter({
  score,
  size = 'lg',
  label = 'Confidence',
  caption,
  className,
}: ConfidenceMeterProps) {
  const safeScore = Math.max(0, Math.min(Math.round(score), 100));
  const tone = getTone(safeScore);
  const diameter = size === 'lg' ? 132 : 72;
  const ringInset = size === 'lg' ? 10 : 6;
  const ringDegrees = `${safeScore * 3.6}deg`;

  return (
    <div className={cn('flex flex-col items-center gap-3', className)}>
      <div
        className="relative grid place-items-center rounded-full border border-border/70"
        style={{
          width: diameter,
          height: diameter,
          background: `conic-gradient(${tone.color} 0deg ${ringDegrees}, ${tone.track} ${ringDegrees} 360deg)`,
        }}
      >
        <div
          className="absolute rounded-full border border-border/60 bg-card"
          style={{
            inset: ringInset,
          }}
        />
        <div className="relative z-10 text-center">
          <div className={cn('font-bold tabular-nums leading-none', tone.text, size === 'lg' ? 'text-4xl' : 'text-xl')}>
            {safeScore}
          </div>
          <div className="mt-1 text-[10px] uppercase tracking-[0.18em] text-muted-foreground/55">
            {label}
          </div>
        </div>
      </div>
      {caption && (
        <p className="max-w-[14rem] text-center text-xs leading-relaxed text-muted-foreground">
          {caption}
        </p>
      )}
    </div>
  );
}
