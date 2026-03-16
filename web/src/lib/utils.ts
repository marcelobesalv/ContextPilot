import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merge Tailwind CSS class names with conflict resolution. */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Format a large number with locale-aware thousands separators. */
export function formatNumber(n: number): string {
  return n.toLocaleString();
}

/** Format a UTC ISO date string to a human-readable local time. */
export function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

/** Return a heatmap colour class based on a relevance score [0, 1]. */
export function scoreColor(score: number): string {
  if (score >= 0.8) return "bg-green-500";
  if (score >= 0.6) return "bg-green-300";
  if (score >= 0.4) return "bg-yellow-400";
  if (score >= 0.2) return "bg-orange-400";
  return "bg-red-400";
}

/** Return a text colour class based on a relevance score. */
export function scoreTextColor(score: number): string {
  if (score >= 0.8) return "text-green-600 dark:text-green-400";
  if (score >= 0.6) return "text-green-500 dark:text-green-300";
  if (score >= 0.4) return "text-yellow-600 dark:text-yellow-400";
  if (score >= 0.2) return "text-orange-500 dark:text-orange-400";
  return "text-red-500 dark:text-red-400";
}
