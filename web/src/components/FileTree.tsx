import { useState } from "react";
import { ChevronRight, ChevronDown, File, Folder } from "lucide-react";
import HeatmapBadge from "@/components/HeatmapBadge";
import { cn, scoreTextColor } from "@/lib/utils";
import type { FileScore } from "@/lib/api";

// ---------------------------------------------------------------------------
// Tree data structure
// ---------------------------------------------------------------------------

interface TreeNode {
  name: string;
  path: string;
  isDir: boolean;
  children: Record<string, TreeNode>;
  file?: FileScore;
}

/** Build a tree from a flat list of file paths. */
function buildTree(files: FileScore[]): TreeNode {
  const root: TreeNode = {
    name: "root",
    path: "",
    isDir: true,
    children: {},
  };

  for (const file of files) {
    const parts = file.rel_path.replace(/\\/g, "/").split("/");
    let node = root;

    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      const isLast = i === parts.length - 1;

      if (!node.children[part]) {
        node.children[part] = {
          name: part,
          path: parts.slice(0, i + 1).join("/"),
          isDir: !isLast,
          children: {},
          file: isLast ? file : undefined,
        };
      }
      node = node.children[part];
    }
  }

  return root;
}

// ---------------------------------------------------------------------------
// Components
// ---------------------------------------------------------------------------

interface TreeNodeProps {
  node: TreeNode;
  depth: number;
  onFileClick?: (file: FileScore) => void;
  selectedPath?: string;
}

function TreeNodeRow({ node, depth, onFileClick, selectedPath }: TreeNodeProps) {
  const [expanded, setExpanded] = useState(depth < 2);
  const hasChildren = Object.keys(node.children).length > 0;
  const isSelected = node.file && node.path === selectedPath;

  const maxScore = node.file
    ? node.file.relevance_score
    : Math.max(
        0,
        ...Object.values(node.children).map((c) =>
          c.file ? c.file.relevance_score : 0
        )
      );

  return (
    <div>
      <button
        type="button"
        className={cn(
          "flex w-full items-center gap-1.5 rounded-sm px-2 py-1 text-sm transition-colors text-left",
          isSelected
            ? "bg-primary/10 text-primary font-medium"
            : "hover:bg-accent text-foreground"
        )}
        style={{ paddingLeft: `${depth * 12 + 8}px` }}
        onClick={() => {
          if (node.isDir) {
            setExpanded((v) => !v);
          } else if (node.file && onFileClick) {
            onFileClick(node.file);
          }
        }}
      >
        {/* Expand/collapse icon for directories */}
        {node.isDir ? (
          hasChildren ? (
            expanded ? (
              <ChevronDown className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
            )
          ) : (
            <span className="w-3.5" />
          )
        ) : (
          <span className="w-3.5" />
        )}

        {/* Icon */}
        {node.isDir ? (
          <Folder className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
        ) : (
          <File className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
        )}

        {/* Name */}
        <span
          className={cn(
            "flex-1 truncate",
            node.file ? scoreTextColor(node.file.relevance_score) : ""
          )}
        >
          {node.name}
        </span>

        {/* Score badge */}
        {node.file && (
          <HeatmapBadge score={node.file.relevance_score} className="ml-auto flex-shrink-0" />
        )}
        {node.isDir && maxScore > 0 && (
          <span
            className="ml-auto h-1.5 w-1.5 flex-shrink-0 rounded-full"
            style={{
              backgroundColor: `hsl(${120 * maxScore}, 80%, 50%)`,
            }}
            title={`Max child score: ${maxScore.toFixed(2)}`}
          />
        )}
      </button>

      {/* Recursive children */}
      {node.isDir && expanded && (
        <div>
          {Object.values(node.children)
            .sort((a, b) => {
              // Directories first, then files; within each group sort by score desc
              if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
              const aScore = a.file?.relevance_score ?? 0;
              const bScore = b.file?.relevance_score ?? 0;
              return bScore - aScore;
            })
            .map((child) => (
              <TreeNodeRow
                key={child.path}
                node={child}
                depth={depth + 1}
                onFileClick={onFileClick}
                selectedPath={selectedPath}
              />
            ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Public component
// ---------------------------------------------------------------------------

interface FileTreeProps {
  /** Scored files to display in the tree. */
  files: FileScore[];
  /** Callback when the user clicks a file node. */
  onFileClick?: (file: FileScore) => void;
  /** Currently selected file path. */
  selectedPath?: string;
}

/**
 * A collapsible file tree with a colour-coded heatmap overlay that
 * visualises each file's relevance score.
 */
export default function FileTree({ files, onFileClick, selectedPath }: FileTreeProps) {
  const tree = buildTree(files);

  if (files.length === 0) {
    return (
      <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
        No files to display
      </div>
    );
  }

  return (
    <div className="overflow-auto font-mono text-xs">
      {Object.values(tree.children)
        .sort((a, b) => {
          if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
          return 0;
        })
        .map((node) => (
          <TreeNodeRow
            key={node.path}
            node={node}
            depth={0}
            onFileClick={onFileClick}
            selectedPath={selectedPath}
          />
        ))}
    </div>
  );
}
