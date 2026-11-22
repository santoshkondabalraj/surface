import { forwardToAgent } from "@/lib/agent-proxy";

export const maxDuration = 300;

// Code Builder (research / clarification / generation phases).
// The agent service runs the LLM; the tools come from the user's role.
export async function POST(request: Request) {
  return forwardToAgent(request, "/agent/code/generate");
}
