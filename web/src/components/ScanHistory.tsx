import { useEffect, useState, useCallback } from "react";
import { Trash2, RefreshCw, Loader2, CheckCircle2, AlertCircle, Clock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { listScans, deleteScan, type Scan } from "@/lib/api";
import { formatDate, formatNumber, cn } from "@/lib/utils";

interface ScanHistoryProps {
  /** Callback when the user selects a scan for detailed view. */
  onSelect: (scan: Scan) => void;
  /** The currently selected scan ID. */
  selectedId?: number;
  /** Trigger a refresh (incremented by parent when a new scan starts). */
  refreshKey?: number;
}

/** Status indicator derived from the scorer_model field. */
function ScanStatus({ model }: { model: string | null }) {
  if (!model) {
    return (
      <span className="flex items-center gap-1 text-xs text-muted-foreground">
        <Clock className="h-3 w-3" />
        Pending
      </span>
    );
  }
  if (model.startsWith("error:")) {
    return (
      <span className="flex items-center gap-1 text-xs text-destructive">
        <AlertCircle className="h-3 w-3" />
        Error
      </span>
    );
  }
  if (model === "pending") {
    return (
      <span className="flex items-center gap-1 text-xs text-yellow-600 dark:text-yellow-400">
        <Loader2 className="h-3 w-3 animate-spin" />
        Processing
      </span>
    );
  }
  return (
    <span className="flex items-center gap-1 text-xs text-green-600 dark:text-green-400">
      <CheckCircle2 className="h-3 w-3" />
      Complete
    </span>
  );
}

/**
 * Displays a chronological list of past scans with status indicators.
 * Supports polling for in-progress scans and deletion of old scans.
 */
export default function ScanHistory({ onSelect, selectedId, refreshKey = 0 }: ScanHistoryProps) {
  const [scans, setScans] = useState<Scan[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchScans = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listScans(50);
      setScans(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load scans");
    } finally {
      setLoading(false);
    }
  }, []);

  // Initial load + re-fetch when refreshKey changes
  useEffect(() => {
    fetchScans();
  }, [fetchScans, refreshKey]);

  // Poll every 5 seconds while any scan is pending/processing
  useEffect(() => {
    const hasPending = scans.some(
      (s) => !s.scorer_model || s.scorer_model === "pending"
    );
    if (!hasPending) return;
    const id = setInterval(fetchScans, 5000);
    return () => clearInterval(id);
  }, [scans, fetchScans]);

  const handleDelete = async (e: React.MouseEvent, scanId: number) => {
    e.stopPropagation();
    if (!confirm("Delete this scan and all its file scores?")) return;
    try {
      await deleteScan(scanId);
      setScans((prev) => prev.filter((s) => s.id !== scanId));
    } catch (err) {
      alert(err instanceof Error ? err.message : "Delete failed");
    }
  };

  if (loading && scans.length === 0) {
    return (
      <div className="flex items-center justify-center py-8 text-sm text-muted-foreground gap-2">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading…
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-2">
        <p className="text-sm text-destructive">{error}</p>
        <Button variant="outline" size="sm" onClick={fetchScans}>
          Retry
        </Button>
      </div>
    );
  }

  if (scans.length === 0) {
    return (
      <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
        No scans yet. Submit a task to get started.
      </div>
    );
  }

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs text-muted-foreground">{scans.length} scan(s)</span>
        <Button variant="ghost" size="icon" onClick={fetchScans} className="h-7 w-7">
          <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
        </Button>
      </div>

      {scans.map((scan) => (
        <button
          key={scan.id}
          type="button"
          onClick={() => onSelect(scan)}
          className={cn(
            "w-full rounded-md border p-3 text-left text-sm transition-colors hover:bg-accent",
            selectedId === scan.id
              ? "border-primary bg-primary/5"
              : "border-transparent bg-card"
          )}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex-1 min-w-0">
              <p className="font-medium truncate">{scan.task}</p>
              <p className="text-xs text-muted-foreground truncate mt-0.5">
                {scan.repository_path.split(/[\\/]/).pop() ?? scan.repository_path}
              </p>
              <div className="flex items-center gap-3 mt-1.5">
                <ScanStatus model={scan.scorer_model} />
                {scan.total_tokens > 0 && (
                  <span className="text-xs text-muted-foreground">
                    {formatNumber(scan.total_tokens)} tokens
                  </span>
                )}
                <span className="text-xs text-muted-foreground">
                  {formatDate(scan.created_at)}
                </span>
              </div>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7 flex-shrink-0 text-muted-foreground hover:text-destructive"
              onClick={(e) => handleDelete(e, scan.id)}
              title="Delete scan"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          </div>
        </button>
      ))}
    </div>
  );
}
