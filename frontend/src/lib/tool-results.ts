/**
 * Structured Tool Result Format
 * Preserves semantic information about tool output for both agent and UI.
 */

export type StructuredContentType = "text" | "table" | "code" | "error" | "list" | "object";

export interface StructuredContentBlock {
  type: StructuredContentType;
  data: unknown;
  metadata?: {
    truncated?: boolean;
    totalCount?: number;
    displayedCount?: number;
    mimeType?: string;
    language?: string;
    rowCount?: number;
    columnCount?: number;
    retryable?: boolean;
  };
}

export interface StructuredToolResult {
  toolName: string;
  success: boolean;
  content: StructuredContentBlock[];
  rawOutput?: string;
  error?: string;
  metadata?: {
    executionTimeMs?: number;
  };
}

export function structureToolResult(
  toolName: string,
  output: unknown,
  metadata?: Record<string, unknown>
): StructuredToolResult {
  try {
    let data = output;
    let rawOutput = "";

    if (typeof output === "string") {
      rawOutput = output;
      try {
        data = JSON.parse(output);
      } catch {
        data = output;
      }
    } else {
      rawOutput = JSON.stringify(output, null, 2);
    }

    const blocks = detectAndStructure(data, toolName);

    return {
      toolName,
      success: true,
      content: blocks,
      rawOutput,
      metadata: {
        executionTimeMs: metadata?.executionTimeMs as number | undefined,
      },
    };
  } catch (error) {
    const errorMsg = error instanceof Error ? error.message : String(error);
    return {
      toolName,
      success: false,
      content: [],
      error: errorMsg,
    };
  }
}

function detectAndStructure(data: unknown, toolName: string): StructuredContentBlock[] {
  if (data && typeof data === "object" && "error" in data) {
    return [
      {
        type: "error",
        data: (data as Record<string, unknown>).error,
        metadata: { retryable: false },
      },
    ];
  }

  if (Array.isArray(data) && data.length > 0) {
    const isTableLike = data.every(
      (item) => typeof item === "object" && item !== null && !Array.isArray(item)
    );

    if (isTableLike) {
      const firstItem = data[0] as Record<string, unknown>;
      const columns = Object.keys(firstItem);
      const displayLimit = 50;
      const truncated = data.length > displayLimit;
      const displayed = data.slice(0, displayLimit);

      return [
        {
          type: "table",
          data: displayed,
          metadata: {
            rowCount: data.length,
            columnCount: columns.length,
            displayedCount: displayed.length,
            truncated,
          },
        },
      ];
    }

    return [
      {
        type: "list",
        data,
        metadata: {
          displayedCount: data.length,
          totalCount: data.length,
        },
      },
    ];
  }

  if (typeof data === "string") {
    const lang = detectLanguage(data, toolName);
    return [
      {
        type: "code",
        data,
        metadata: {
          language: lang,
        },
      },
    ];
  }

  if (typeof data === "object" && data !== null) {
    return [
      {
        type: "object",
        data,
      },
    ];
  }

  return [
    {
      type: "text",
      data: String(data),
    },
  ];
}

function detectLanguage(
  content: string,
  toolName: string
): string {
  if (toolName.includes("sql")) return "sql";
  if (toolName.includes("xml")) return "xml";
  if (toolName.includes("json")) return "json";
  if (toolName.includes("schema")) return "yaml";

  if (content.includes("SELECT") || content.includes("FROM")) return "sql";
  if (content.includes("<") && content.includes("/>")) return "xml";
  if (content.startsWith("{") || content.startsWith("[")) return "json";
  if (content.includes("```")) return "markdown";

  return "text";
}

export function formatForAgent(result: StructuredToolResult): string {
  const blocks = result.content
    .map((block) => {
      switch (block.type) {
        case "table":
          const rows = Array.isArray(block.data) ? block.data.length : 0;
          const cols = block.metadata?.columnCount ?? 0;
          let msg = `Table with ${rows} rows, ${cols} columns`;
          if (block.metadata?.truncated) {
            msg += ` (showing ${block.metadata.displayedCount}/${block.metadata.totalCount})`;
          }
          msg += `:\n${JSON.stringify(block.data, null, 2)}`;
          return msg;

        case "list":
          return `List of ${block.metadata?.totalCount ?? "unknown"} items:\n${JSON.stringify(block.data, null, 2)}`;

        case "code":
          return `Code (${block.metadata?.language || "text"}):\n\`\`\`${block.metadata?.language || ""}\n${block.data}\n\`\`\``;

        case "error":
          return `Error: ${block.data}`;

        case "object":
          return `Object:\n${JSON.stringify(block.data, null, 2)}`;

        case "text":
        default:
          return String(block.data);
      }
    })
    .join("\n\n");

  if (!result.success) {
    return `Tool error: ${result.error}\n${blocks}`;
  }

  return blocks;
}
