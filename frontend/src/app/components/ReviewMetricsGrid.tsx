interface MetricCard {
  label: string;
  value: string | number;
  sub: string;
  alert: boolean;
}

interface ReviewMetricsGridProps {
  cards: MetricCard[];
}

export function ReviewMetricsGrid({ cards }: ReviewMetricsGridProps) {
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <div key={card.label} className="rounded border border-border bg-card px-6 py-5">
          <div className="text-[10px] tracking-[0.18em] text-muted-foreground/55 uppercase mb-2">
            {card.label}
          </div>
          <div
            className={`text-5xl font-bold tabular-nums leading-none mb-2 ${
              card.alert ? 'text-warning' : 'text-foreground'
            }`}
          >
            {card.value}
          </div>
          <div className={`text-sm ${card.alert ? 'text-warning/80' : 'text-muted-foreground/55'}`}>
            {card.sub}
          </div>
        </div>
      ))}
    </div>
  );
}
