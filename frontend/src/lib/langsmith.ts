import "server-only";

export interface TraceMetadata {
  requestId: string;
  persona?: string;
  messageCount: number;
  model: string;
  loopIteration: number;
  timestamp: number;
  [key: string]: any;
}

export function getTracingConfig() {
  return {
    enabled: !!process.env.LANGSMITH_API_KEY,
    apiKey: process.env.LANGSMITH_API_KEY,
    project: process.env.LANGSMITH_PROJECT ?? "tastemaker-bot",
    endpoint: process.env.LANGSMITH_ENDPOINT ?? "https://api.smith.langchain.com",
  };
}

export async function traceToolCall<T>(
  toolName: string,
  toolInput: Record<string, unknown>,
  executeFn: () => Promise<T>,
  context?: Record<string, unknown>
): Promise<T> {
  const startTime = performance.now();
  const config = getTracingConfig();

  if (!config.enabled) {
    return executeFn();
  }

  try {
    const result = await executeFn();
    const duration = performance.now() - startTime;

    console.log(
      JSON.stringify({
        type: "tool_call",
        tool: toolName,
        duration_ms: Math.round(duration),
        status: "success",
        ...context,
      })
    );

    return result;
  } catch (error) {
    const duration = performance.now() - startTime;
    console.log(
      JSON.stringify({
        type: "tool_call",
        tool: toolName,
        duration_ms: Math.round(duration),
        status: "error",
        error: error instanceof Error ? error.message : String(error),
        ...context,
      })
    );
    throw error;
  }
}
