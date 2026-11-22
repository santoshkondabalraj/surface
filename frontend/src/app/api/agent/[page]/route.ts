import { forwardToAgent } from "@/lib/agent-proxy";

export const maxDuration = 300;

// Inventory page chat: the agent service runs the LLM; the tools come from the user's role
export async function POST(request: Request, { params }: { params: Promise<{ page: string }> }) {
  const { page } = await params;
  return forwardToAgent(request, `/agent/${encodeURIComponent(page)}/chat`);
}
