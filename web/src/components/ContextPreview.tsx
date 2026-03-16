import { useState } from "react";
import { Copy, Check, Download, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { getBundle } from "@/lib/api";
import { cn } from "@/lib/utils";

interface ContextPreviewProps {
  /** ID of the scan whose bundle should be previewed. */
  scanId: number;
  /** Estimated token count to display. */
  estimatedTokens?: number;
}

/**
 * Fetches and displays the Markdown context bundle for a given scan.
 * Provides one-click copy and download functionality.
 */
export default function ContextPreview({ scanId, estimatedTokens }: ContextPreviewProps) {
  const [content, setContent] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const fetchBundle = async () => {
    setLoading(true);
    setError(null);
    try {
      const bundle = await getBundle(scanId);
      setContent(bundle.content);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load bundle");
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = async () => {
    if (!content) return;
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback for environments without clipboard API
      const ta = document.createElement("textarea");
      ta.value = content;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleDownload = () => {
    if (!content) return;
    const blob = new Blob([content], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `context-scan-${scanId}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex flex-col gap-3 h-full">
      {/* Header bar */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold">Context Bundle</h3>
          {estimatedTokens !== undefined && (
            <span className="text-xs text-muted-foreground">
              ~{estimatedTokens.toLocaleString()} tokens
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {!content && !loading && (
            <Button variant="outline" size="sm" onClick={fetchBundle}>
              Load Bundle
            </Button>
          )}
          {content && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={handleCopy}
                className={cn(copied && "text-green-600 border-green-500")}
              >
                {copied ? (
                  <>
                    <Check className="mr-1.5 h-3.5 w-3.5" />
                    Copied!
                  </>
                ) : (
                  <>
                    <Copy className="mr-1.5 h-3.5 w-3.5" />
                    Copy
                  </>
                )}
              </Button>
              <Button variant="outline" size="sm" onClick={handleDownload}>
                <Download className="mr-1.5 h-3.5 w-3.5" />
                Download
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Content area */}
      <div className="flex-1 min-h-0">
        {loading && (
          <div className="flex h-full items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading bundle…
          </div>
        )}
        {error && (
          <div className="rounded-md border border-destructive/50 bg-destructive/10 p-3 text-sm text-destructive">
            {error}
          </div>
        )}
        {content && !loading && (
          <pre className="h-full overflow-auto rounded-md border bg-muted/50 p-4 text-xs leading-relaxed font-mono whitespace-pre-wrap break-words">
            {content}
          </pre>
        )}
        {!content && !loading && !error && (
          <div className="flex h-full items-center justify-center rounded-md border-2 border-dashed">
            <p className="text-sm text-muted-foreground">
              Click "Load Bundle" to preview the context
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
