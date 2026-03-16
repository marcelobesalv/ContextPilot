import { useState } from "react";
import { Loader2, Zap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { createScan, type ScanRequest } from "@/lib/api";

interface TaskInputProps {
  /** Callback invoked when a scan has been successfully submitted. */
  onScanStarted: (scanId: number) => void;
  /** Optional default repository path. */
  defaultPath?: string;
}

/**
 * Form for submitting a new ContextPilot scan task.
 * Supports optional advanced settings (token budget, offline mode, top-N).
 */
export default function TaskInput({ onScanStarted, defaultPath = "." }: TaskInputProps) {
  const [task, setTask] = useState("");
  const [repoPath, setRepoPath] = useState(defaultPath);
  const [budget, setBudget] = useState("32000");
  const [topN, setTopN] = useState("30");
  const [stripComments, setStripComments] = useState(false);
  const [offline, setOffline] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!task.trim()) return;

    setLoading(true);
    setError(null);

    const body: ScanRequest = {
      repository_path: repoPath.trim() || ".",
      task: task.trim(),
      strip_comments: stripComments,
      offline,
      token_budget: budget ? parseInt(budget, 10) : undefined,
      top_n: topN ? parseInt(topN, 10) : undefined,
    };

    try {
      const scan = await createScan(body);
      onScanStarted(scan.id);
      setTask("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start scan");
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="task">What are you working on?</Label>
        <Input
          id="task"
          placeholder="e.g. Add OAuth2 login with Google"
          value={task}
          onChange={(e) => setTask(e.target.value)}
          required
          autoFocus
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor="repo-path">Repository path</Label>
        <Input
          id="repo-path"
          placeholder="/home/user/my-project"
          value={repoPath}
          onChange={(e) => setRepoPath(e.target.value)}
        />
      </div>

      <button
        type="button"
        className="text-xs text-muted-foreground underline-offset-2 hover:underline"
        onClick={() => setShowAdvanced((v) => !v)}
      >
        {showAdvanced ? "Hide" : "Show"} advanced options
      </button>

      {showAdvanced && (
        <div className="rounded-md border p-4 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-1">
              <Label htmlFor="budget">Token budget</Label>
              <Input
                id="budget"
                type="number"
                min={1000}
                step={1000}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="top-n">Top N files</Label>
              <Input
                id="top-n"
                type="number"
                min={1}
                value={topN}
                onChange={(e) => setTopN(e.target.value)}
              />
            </div>
          </div>

          <div className="flex items-center justify-between">
            <div className="space-y-0.5">
              <Label htmlFor="strip-comments">Strip comments</Label>
              <p className="text-xs text-muted-foreground">Remove code comments to save tokens</p>
            </div>
            <Switch
              id="strip-comments"
              checked={stripComments}
              onCheckedChange={setStripComments}
            />
          </div>

          <div className="flex items-center justify-between">
            <div className="space-y-0.5">
              <Label htmlFor="offline">Offline mode</Label>
              <p className="text-xs text-muted-foreground">Use keyword heuristics (no API key needed)</p>
            </div>
            <Switch
              id="offline"
              checked={offline}
              onCheckedChange={setOffline}
            />
          </div>
        </div>
      )}

      {error && (
        <p className="text-sm text-destructive">{error}</p>
      )}

      <Button type="submit" disabled={loading || !task.trim()} className="w-full">
        {loading ? (
          <>
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Starting scan…
          </>
        ) : (
          <>
            <Zap className="mr-2 h-4 w-4" />
            Generate Context Bundle
          </>
        )}
      </Button>
    </form>
  );
}
