import { forwardToAgent } from "@/lib/agent-proxy";

export const maxDuration = 300;

// General chat (Order Enquiry, Root Cause Analysis, Query Generator, /chat page).
// The LLM, prompt and tool loop run in the agent service.
export async function POST(request: Request) {
  return forwardToAgent(request, "/agent/chat");
}
