/**
 * Query Type Detection & Persona Routing Engine
 *
 * Automatically detects the type of user query and recommends the best persona
 * to handle it efficiently.
 */

export type QueryType =
  | "DATA_RETRIEVAL"
  | "ANALYSIS_DEBUGGING"
  | "IMPLEMENTATION"
  | "OPERATIONAL_REPORTING"
  | "GUIDANCE"
  | "UNKNOWN";

export type Persona = "support" | "research" | "coding" | "operations";

export interface DetectionResult {
  queryType: QueryType;
  persona: Persona;
  confidence: number;
  explanation: string;
  matchedKeywords: string[];
}

const QUERY_PATTERNS: Record<QueryType, {
  keywords: string[];
  negativeKeywords?: string[];
  persona: Persona;
  description: string;
  weight: number;
}> = {
  DATA_RETRIEVAL: {
    keywords: [
      "find", "list", "show", "query", "get", "fetch", "search", "retrieve",
      "check", "which", "what orders", "what products", "how many", "count"
    ],
    negativeKeywords: ["diagnose", "why did", "error", "exception", "build", "create"],
    persona: "research",
    description: "Query for specific data or records from the system",
    weight: 1.0
  },

  ANALYSIS_DEBUGGING: {
    keywords: [
      "diagnose", "why", "error", "exception", "failed", "problem", "issue",
      "debug", "analyze", "investigate", "root cause"
    ],
    negativeKeywords: ["build", "create", "implement", "report"],
    persona: "support",
    description: "Diagnose problems, analyze failures, and debug issues",
    weight: 1.0
  },

  IMPLEMENTATION: {
    keywords: [
      "build", "create", "implement", "write", "generate", "scaffold", "add",
      "develop", "code", "service", "function", "endpoint"
    ],
    negativeKeywords: ["diagnose", "find", "query", "list", "report"],
    persona: "coding",
    description: "Build, implement, or generate code and infrastructure",
    weight: 1.0
  },

  OPERATIONAL_REPORTING: {
    keywords: [
      "report", "summary", "overview", "metrics", "performance", "trend",
      "dashboard", "analytics", "statistics", "volume"
    ],
    negativeKeywords: ["build", "create", "specific order"],
    persona: "operations",
    description: "Generate operational reports, summaries, and metrics",
    weight: 1.0
  },

  GUIDANCE: {
    keywords: [
      "how to", "how do i", "explain", "what is", "describe", "tell me about",
      "best practice", "recommendation", "suggest", "guide"
    ],
    negativeKeywords: [],
    persona: "support",
    description: "Provide guidance, explanations, and best practices",
    weight: 0.8
  },

  UNKNOWN: {
    keywords: [],
    persona: "support",
    description: "Could not determine query type",
    weight: 0
  }
};

function scoreQueryType(
  message: string,
  pattern: typeof QUERY_PATTERNS[QueryType]
): { score: number; matchedKeywords: string[] } {
  const lowerMessage = message.toLowerCase();
  const matchedKeywords: string[] = [];
  let score = 0;

  const tokens = lowerMessage.match(/\b\w+\b/g) || [];
  const tokenSet = new Set(tokens);

  const sortedKeywords = [...pattern.keywords].sort((a, b) => b.length - a.length);

  for (const keyword of sortedKeywords) {
    if (keyword.includes(" ")) {
      if (lowerMessage.includes(keyword)) {
        matchedKeywords.push(keyword);
        score += pattern.weight * 1.5;
      }
    } else if (keyword.match(/^[^\w]/) || keyword.match(/[^\w]$/)) {
      if (lowerMessage.includes(keyword)) {
        matchedKeywords.push(keyword);
        score += pattern.weight;
      }
    } else {
      if (tokenSet.has(keyword)) {
        matchedKeywords.push(keyword);
        score += pattern.weight;
      }
    }
  }

  if (pattern.negativeKeywords) {
    for (const negKeyword of pattern.negativeKeywords) {
      if (tokenSet.has(negKeyword) || lowerMessage.includes(negKeyword)) {
        score = Math.max(0, score - pattern.weight * 0.5);
      }
    }
  }

  return { score, matchedKeywords };
}

function calculateConfidence(
  winnerScore: number,
  pattern: typeof QUERY_PATTERNS[QueryType]
): number {
  if (winnerScore === 0) return 0;

  const normalized = Math.tanh(winnerScore / 6);

  return Math.min(normalized, 0.95);
}

export function detectQueryType(userMessage: string): DetectionResult {
  const scores: Record<QueryType, { score: number; matchedKeywords: string[] }> = {
    DATA_RETRIEVAL: { score: 0, matchedKeywords: [] },
    ANALYSIS_DEBUGGING: { score: 0, matchedKeywords: [] },
    IMPLEMENTATION: { score: 0, matchedKeywords: [] },
    OPERATIONAL_REPORTING: { score: 0, matchedKeywords: [] },
    GUIDANCE: { score: 0, matchedKeywords: [] },
    UNKNOWN: { score: 0, matchedKeywords: [] },
  };

  for (const [queryType, pattern] of Object.entries(QUERY_PATTERNS)) {
    if (queryType === "UNKNOWN") continue;
    scores[queryType as QueryType] = scoreQueryType(userMessage, pattern);
  }

  let winnerType: QueryType = "UNKNOWN";
  let winnerScore = 0;
  let winnerPattern = QUERY_PATTERNS.UNKNOWN;

  for (const [queryType, { score }] of Object.entries(scores)) {
    if (score > winnerScore) {
      winnerScore = score;
      winnerType = queryType as QueryType;
      winnerPattern = QUERY_PATTERNS[queryType as QueryType];
    }
  }

  if (winnerScore === 0) {
    winnerType = "GUIDANCE";
    winnerPattern = QUERY_PATTERNS.GUIDANCE;
  }

  const confidence = calculateConfidence(winnerScore, winnerPattern);
  const matchedKeywords = scores[winnerType]?.matchedKeywords || [];

  return {
    queryType: winnerType,
    persona: winnerPattern.persona,
    confidence,
    explanation: `${winnerPattern.description} (${(confidence * 100).toFixed(0)}% confident)`,
    matchedKeywords
  };
}

export function resolvePersona(
  userSelectedPersona: string | undefined,
  detection: DetectionResult
): { persona: Persona; source: "user_override" | "auto_detected" | "default"; confidence: number } {
  if (userSelectedPersona && userSelectedPersona !== "auto") {
    return {
      persona: userSelectedPersona as Persona,
      source: "user_override",
      confidence: 0
    };
  }

  if (detection.confidence < 0.4) {
    return {
      persona: userSelectedPersona ? (userSelectedPersona as Persona) : "support",
      source: "default",
      confidence: detection.confidence
    };
  }

  return {
    persona: detection.persona,
    source: "auto_detected",
    confidence: detection.confidence
  };
}
