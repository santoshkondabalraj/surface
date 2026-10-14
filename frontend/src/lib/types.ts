export type MessageRole = "user" | "assistant";

export interface Space {
  id: string;
  name: string;
  icon: string;
  createdAt: number;
}

export interface ToolCall {
  id: string;
  toolName: string;
  input: Record<string, unknown>;
  output?: string;
  error?: string;
  status: "pending" | "running" | "completed" | "failed";
}

export interface FileAttachment {
  name: string;
  type: "excel" | "csv";
  rowCount: number;
  preview: string;
}

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  toolCalls: ToolCall[];
  timestamp: number;
  isStreaming?: boolean;
  attachments?: FileAttachment[];
}

export interface Conversation {
  id: string;
  title: string;
  messages: Message[];
  spaceId?: string;
  createdAt: number;
  updatedAt: number;
}

export type StreamEvent =
  | { type: "text_delta"; delta: string }
  | { type: "tool_start"; toolCallId: string; toolName: string; input: Record<string, unknown> }
  | { type: "tool_input"; toolCallId: string; input: Record<string, unknown> }
  | { type: "tool_end"; toolCallId: string; output: string; structured?: Record<string, unknown> }
  | { type: "tool_error"; toolCallId: string; error: string }
  | { type: "message_stop" }
  | { type: "error"; message: string };

export interface MCPTool {
  name: string;
  description?: string;
  inputSchema: Record<string, unknown>;
}

export interface MCPResource {
  uri: string;
  name: string;
  description?: string;
  mimeType?: string;
}

export interface MCPPrompt {
  name: string;
  description?: string;
  arguments?: Array<{ name: string; description?: string; required?: boolean }>;
}
