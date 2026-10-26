import { forwardToAgent } from "@/lib/agent-proxy";

export const maxDuration = 300;

// Code Builder (research / clarification / generation phases).
// The agent service checks screen:code_builder and runs the LLM.
export async function POST(request: Request) {
  return forwardToAgent(request, "/agent/code/generate");
}
