import { cn, scoreColor } from "@/lib/utils";

interface HeatmapBadgeProps {
  /** Relevance score in [0, 1]. */
  score: number;
  /** Optional additional class names. */
  className?: string;
  /** Show the numeric score as a label. */
  showLabel?: boolean;
}

/**
 * A compact coloured pill that visualises a relevance score on a heatmap
 * from red (low) through orange/yellow to green (high).
 */
export default function HeatmapBadge({
  score,
  className,
  showLabel = true,
}: HeatmapBadgeProps) {
  const clampedScore = Math.max(0, Math.min(1, score));
  const colorClass = scoreColor(clampedScore);
  const label = clampedScore.toFixed(2);

  return (
    <span
      title={`Relevance score: ${label}`}
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-white",
        colorClass,
        className
      )}
    >
      {showLabel && label}
    </span>
  );
}
