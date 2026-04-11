interface LiveIndicatorProps {
  isLive: boolean;
}

export function LiveIndicator({ isLive }: LiveIndicatorProps) {
  return (
    <span
      className="inline-flex items-center gap-1.5 px-2 py-0.5 text-[9px] font-semibold uppercase tracking-[0.16em] border rounded"
      role="status"
      aria-label={isLive ? 'Real-time connection active' : 'Polling for updates'}
    >
      <span
        className={`size-1.5 rounded-full ${
          isLive ? 'bg-success animate-pulse' : 'bg-muted-foreground/40'
        }`}
      />
      <span className={isLive ? 'text-success border-success/25' : 'text-muted-foreground/60 border-border'}>
        {isLive ? 'LIVE' : 'POLLING'}
      </span>
    </span>
  );
}
