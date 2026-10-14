import "server-only";

interface LangSmithRun {
  id: string;
  name: string;
  run_type: "llm" | "chain" | "tool";
  inputs: Record<string, unknown>;
  outputs?: Record<string, unknown>;
  start_time: number;
  end_time?: number;
  error?: string;
}

export class LangSmithTracer {
  private getConfig() {
    return {
      apiKey: process.env.LANGSMITH_API_KEY || "",
      endpoint: process.env.LANGSMITH_ENDPOINT || "https://api.smith.langchain.com",
      project: process.env.LANGSMITH_PROJECT || "default",
      enabled: !!process.env.LANGSMITH_API_KEY,
    };
  }

  async createRun(input: {
    name: string;
    runType: "llm" | "chain" | "tool";
    inputs: Record<string, unknown>;
  }): Promise<string> {
    const config = this.getConfig();
    if (!config.enabled) return "";

    try {
      const runId = this.generateId();
      const response = await fetch(`${config.endpoint}/api/v1/runs`, {
        method: "POST",
        headers: {
          "x-api-key": config.apiKey,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          id: runId,
          name: input.name,
          run_type: input.runType,
          inputs: input.inputs,
          project_name: config.project,
          start_time: Date.now(),
        }),
      });

      if (!response.ok) {
        console.warn(`[LangSmith] Failed to create run: ${response.status}`);
        return "";
      }

      return runId;
    } catch (error) {
      console.warn(`[LangSmith] Error creating run:`, error);
      return "";
    }
  }

  async endRun(input: {
    runId: string;
    outputs?: Record<string, unknown>;
    error?: string;
  }): Promise<void> {
    const config = this.getConfig();
    if (!config.enabled || !input.runId) return;

    try {
      const response = await fetch(`${config.endpoint}/api/v1/runs/${input.runId}`, {
        method: "PATCH",
        headers: {
          "x-api-key": config.apiKey,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          outputs: input.outputs || null,
          error: input.error || null,
          end_time: Date.now(),
        }),
      });

      if (!response.ok) {
        console.warn(`[LangSmith] Failed to end run: ${response.status}`);
      }
    } catch (error) {
      console.warn(`[LangSmith] Error ending run:`, error);
    }
  }

  async logSpan(input: {
    name: string;
    runType: "llm" | "chain" | "tool";
    inputs: Record<string, unknown>;
    outputs?: Record<string, unknown>;
    error?: string;
    durationMs: number;
  }): Promise<void> {
    const config = this.getConfig();
    if (!config.enabled) return;

    console.log(`[LangSmith] Sending span: ${input.name} (project: ${config.project})`);

    try {
      const now = Date.now();
      const outputs = input.outputs || {};

      if (outputs.usage && input.runType === "llm") {
        Object.assign(outputs, outputs.usage);
        delete outputs.usage;
      }

      let cost = null;
      if (outputs.cost_usd) {
        cost = outputs.cost_usd;
      }

      const payload = {
        id: this.generateId(),
        name: input.name,
        run_type: input.runType,
        inputs: input.inputs,
        outputs,
        error: input.error || null,
        project_name: config.project,
        start_time: now - input.durationMs,
        end_time: now,
        ...(cost !== null && { total_cost: cost }),
      };

      const response = await fetch(`${config.endpoint}/api/v1/runs`, {
        method: "POST",
        headers: {
          "x-api-key": config.apiKey,
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        console.warn(`[LangSmith] Failed to log span: ${response.status}`);
      }
    } catch (error) {
      console.error(`[LangSmith] Error logging span:`, error);
    }
  }

  private generateId(): string {
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
      const r = (Math.random() * 16) | 0;
      const v = c === "x" ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }
}

export const tracer = new LangSmithTracer();
