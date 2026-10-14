import type { StreamEvent } from "@/lib/types";

interface StreamingOptions {
  endpoint?: string;
  phase?: "research" | "clarification" | "generation";
  session_id?: string;
  research_context?: Record<string, any>;
  clarifications?: Array<{ question: string; answer: string }>;
  onText: (delta: string) => void;
  onToolStart?: (toolName: string, toolCallId: string) => void;
  onToolEnd?: (toolCallId: string, output: string) => void;
  onToolError?: (toolCallId: string, error: string) => void;
  onMessageStop?: () => void;
  onError?: (error: string) => void;
}

export async function streamChat(
  messages: Array<{ role: "user" | "assistant"; content: string }>,
  options: StreamingOptions
): Promise<void> {
  try {
    const endpoint = options.endpoint || "/api/chat";
    const requestBody: any = { messages };

    if (options.phase) {
      requestBody.phase = options.phase;
      requestBody.session_id = options.session_id;
      requestBody.research_context = options.research_context;
      requestBody.clarifications = options.clarifications;
    }

    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
    });

    if (!response.ok) {
      const errorBody = await response.text();
      throw new Error(`API error ${response.status}: ${errorBody}`);
    }

    const reader = response.body?.getReader();
    if (!reader) throw new Error("No response stream");

    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines[lines.length - 1];

      for (const line of lines.slice(0, -1)) {
        if (!line.startsWith("data: ")) continue;

        try {
          const event = JSON.parse(line.slice(6)) as StreamEvent;

          if (event.type === "text_delta" && event.delta) {
            options.onText(event.delta);
          } else if (event.type === "tool_start" && options.onToolStart) {
            options.onToolStart(event.toolName || "", event.toolCallId || "");
          } else if (event.type === "tool_end" && options.onToolEnd) {
            options.onToolEnd(event.toolCallId || "", event.output || "");
          } else if (event.type === "tool_error" && options.onToolError) {
            options.onToolError(event.toolCallId || "", event.error || "");
          } else if (event.type === "message_stop" && options.onMessageStop) {
            options.onMessageStop();
          } else if (event.type === "error" && options.onError) {
            options.onError(event.message || "Unknown error");
          }
        } catch {
          // Silently skip malformed events
        }
      }
    }

    if (buffer && buffer.startsWith("data: ")) {
      try {
        const event = JSON.parse(buffer.slice(6)) as StreamEvent;
        if (event.type === "text_delta" && event.delta) {
          options.onText(event.delta);
        } else if (event.type === "message_stop" && options.onMessageStop) {
          options.onMessageStop();
        }
      } catch {
        // Silently skip
      }
    }
  } catch (err) {
    const message = err instanceof Error ? err.message : "Unknown error";
    if (options.onError) options.onError(message);
    throw err;
  }
}
