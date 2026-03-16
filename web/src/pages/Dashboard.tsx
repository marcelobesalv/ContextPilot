import { useState, useEffect } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import TaskInput from "@/components/TaskInput";
import ScanHistory from "@/components/ScanHistory";
import FileTree from "@/components/FileTree";
import ContextPreview from "@/components/ContextPreview";
import { getScan, type Scan, type ScanDetail, type FileScore } from "@/lib/api";
import { formatNumber } from "@/lib/utils";
import { Separator } from "@/components/ui/separator";
import HeatmapBadge from "@/components/HeatmapBadge";

/**
 * Main dashboard page.
 *
 * Layout:
 *  ┌─────────────┬────────────────────────────────────┐
 *  │ Task form   │  File tree heatmap  │  Preview/tab │
 *  │ Scan history│                     │              │
 *  └─────────────┴────────────────────────────────────┘
 */
export default function Dashboard() {
  const [selectedScan, setSelectedScan] = useState<Scan | null>(null);
  const [scanDetail, setScanDetail] = useState<ScanDetail | null>(null);
  const [selectedFile, setSelectedFile] = useState<FileScore | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Fetch full scan detail when selection changes
  useEffect(() => {
    if (!selectedScan) {
      setScanDetail(null);
      setSelectedFile(null);
      return;
    }

    let cancelled = false;
    const load = async () => {
      setLoadingDetail(true);
      try {
        const detail = await getScan(selectedScan.id);
        if (!cancelled) {
          setScanDetail(detail);
          setSelectedFile(null);
        }
      } catch {
        // ignore transient errors; user can reselect
      } finally {
        if (!cancelled) setLoadingDetail(false);
      }
    };

    load();

    // Poll while processing
    const isPending =
      !selectedScan.scorer_model || selectedScan.scorer_model === "pending";
    if (isPending) {
      const id = setInterval(async () => {
        const detail = await getScan(selectedScan.id).catch(() => null);
        if (detail && !cancelled) {
          setScanDetail(detail);
          if (detail.scorer_model && detail.scorer_model !== "pending") {
            clearInterval(id);
          }
        }
      }, 3000);
      return () => {
        cancelled = true;
        clearInterval(id);
      };
    }

    return () => {
      cancelled = true;
    };
  }, [selectedScan]);

  const handleScanStarted = (scanId: number) => {
    setRefreshKey((k) => k + 1);
    // Optimistically create a placeholder scan for polling
    setSelectedScan({
      id: scanId,
      repository_path: "",
      task: "",
      scorer_model: "pending",
      total_files: 0,
      included_full: 0,
      included_summary: 0,
      dropped: 0,
      total_tokens: 0,
      output_path: null,
      created_at: new Date().toISOString(),
    });
  };

  return (
    <div className="flex h-full overflow-hidden">
      {/* Left panel: task input + history */}
      <div className="w-80 flex-shrink-0 border-r flex flex-col overflow-hidden">
        <div className="p-4 border-b">
          <h2 className="font-semibold mb-3 text-sm">New Scan</h2>
          <TaskInput onScanStarted={handleScanStarted} />
        </div>
        <div className="flex-1 overflow-auto p-4">
          <h2 className="font-semibold mb-2 text-sm">History</h2>
          <ScanHistory
            onSelect={setSelectedScan}
            selectedId={selectedScan?.id}
            refreshKey={refreshKey}
          />
        </div>
      </div>

      {/* Right panel: file tree + preview */}
      {selectedScan ? (
        <div className="flex-1 flex overflow-hidden">
          {/* File tree */}
          <div className="w-72 flex-shrink-0 border-r flex flex-col overflow-hidden">
            <div className="p-3 border-b">
              <h3 className="text-sm font-semibold">File Relevance</h3>
              {scanDetail && (
                <p className="text-xs text-muted-foreground mt-0.5">
                  {scanDetail.files.length} files · ~{formatNumber(scanDetail.total_tokens)} tokens
                </p>
              )}
            </div>
            <div className="flex-1 overflow-auto p-2">
              {loadingDetail ? (
                <div className="flex h-32 items-center justify-center text-xs text-muted-foreground">
                  Loading…
                </div>
              ) : scanDetail ? (
                <FileTree
                  files={scanDetail.files}
                  onFileClick={setSelectedFile}
                  selectedPath={selectedFile?.rel_path}
                />
              ) : (
                <div className="flex h-32 items-center justify-center text-xs text-muted-foreground">
                  No files loaded
                </div>
              )}
            </div>

            {/* Legend */}
            <div className="p-2 border-t">
              <div className="flex items-center gap-2 flex-wrap">
                {([0.9, 0.7, 0.5, 0.3, 0.1] as const).map((s) => (
                  <div key={s} className="flex items-center gap-1">
                    <HeatmapBadge score={s} showLabel={false} className="h-2 w-2 rounded-full p-0" />
                    <span className="text-xs text-muted-foreground">{s.toFixed(1)}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Detail panel */}
          <div className="flex-1 overflow-hidden flex flex-col">
            <Tabs defaultValue="preview" className="flex flex-col h-full">
              <div className="border-b px-4 pt-3 flex items-center gap-4">
                <TabsList>
                  <TabsTrigger value="preview">Bundle Preview</TabsTrigger>
                  <TabsTrigger value="file">File Detail</TabsTrigger>
                  <TabsTrigger value="stats">Stats</TabsTrigger>
                </TabsList>
                {selectedScan && (
                  <p className="text-xs text-muted-foreground truncate max-w-xs">
                    {selectedScan.task}
                  </p>
                )}
              </div>

              <TabsContent value="preview" className="flex-1 overflow-hidden p-4">
                <ContextPreview
                  scanId={selectedScan.id}
                  estimatedTokens={scanDetail?.total_tokens}
                />
              </TabsContent>

              <TabsContent value="file" className="flex-1 overflow-auto p-4">
                {selectedFile ? (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold font-mono">{selectedFile.rel_path}</h3>
                      <HeatmapBadge score={selectedFile.relevance_score} />
                    </div>
                    <Separator />
                    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                      <dt className="text-muted-foreground">Extension</dt>
                      <dd>{selectedFile.extension ?? "—"}</dd>
                      <dt className="text-muted-foreground">Tokens</dt>
                      <dd>{formatNumber(selectedFile.token_count)}</dd>
                      <dt className="text-muted-foreground">Relevance score</dt>
                      <dd className="font-medium">{selectedFile.relevance_score.toFixed(4)}</dd>
                    </dl>
                    {selectedFile.summary && (
                      <div className="rounded-md bg-muted p-3 text-xs">
                        <p className="font-medium mb-1">Summary</p>
                        <p>{selectedFile.summary}</p>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
                    Click a file in the tree to see details
                  </div>
                )}
              </TabsContent>

              <TabsContent value="stats" className="flex-1 overflow-auto p-4">
                {scanDetail ? (
                  <div className="space-y-4">
                    <h3 className="text-sm font-semibold">Scan Statistics</h3>
                    <dl className="grid grid-cols-2 gap-x-8 gap-y-3 text-sm">
                      <dt className="text-muted-foreground">Repository</dt>
                      <dd className="font-mono truncate text-xs">
                        {scanDetail.repository_path}
                      </dd>
                      <dt className="text-muted-foreground">Task</dt>
                      <dd className="truncate">{scanDetail.task}</dd>
                      <dt className="text-muted-foreground">Model</dt>
                      <dd>{scanDetail.scorer_model ?? "heuristic"}</dd>
                      <dt className="text-muted-foreground">Total files</dt>
                      <dd>{formatNumber(scanDetail.total_files)}</dd>
                      <dt className="text-muted-foreground">Full includes</dt>
                      <dd>{formatNumber(scanDetail.included_full)}</dd>
                      <dt className="text-muted-foreground">Summaries</dt>
                      <dd>{formatNumber(scanDetail.included_summary)}</dd>
                      <dt className="text-muted-foreground">Dropped</dt>
                      <dd>{formatNumber(scanDetail.dropped)}</dd>
                      <dt className="text-muted-foreground">Total tokens</dt>
                      <dd className="font-medium">{formatNumber(scanDetail.total_tokens)}</dd>
                    </dl>
                  </div>
                ) : (
                  <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
                    Select a completed scan to view statistics
                  </div>
                )}
              </TabsContent>
            </Tabs>
          </div>
        </div>
      ) : (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center space-y-2">
            <p className="text-lg font-medium text-muted-foreground">
              Submit a scan task to get started
            </p>
            <p className="text-sm text-muted-foreground">
              ContextPilot will rank your files by relevance and generate an optimised context bundle
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
