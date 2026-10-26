import { forwardToAgent } from "@/lib/agent-proxy";

export const maxDuration = 300;

// Inventory screen chat: the agent service checks the screen permission and runs the LLM
export async function POST(request: Request, { params }: { params: Promise<{ screen: string }> }) {
  const { screen } = await params;
  return forwardToAgent(request, `/agent/${encodeURIComponent(screen)}/chat`);
}
