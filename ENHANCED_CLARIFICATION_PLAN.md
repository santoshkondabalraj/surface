# Enhanced Clarification Flow with Research Evidence - Detailed Plan

## EXECUTIVE SUMMARY

Transform the Code Generation clarification phase from generic Q&A to **evidence-grounded, interactive dialogue** similar to Inventory Diagnosis screen, while maintaining **actual production code generation** (not samples).

**Key Principle**: Show what agent discovered during research → ask questions grounded in that evidence → support dynamic follow-ups based on user answers → then generate full production-quality code.

---

## 1. RESEARCH PHASE: STRUCTURED EVIDENCE OUTPUT

### Current Behavior (Mock)
```
"Research phase completed. Found Sterling APIs and patterns."
```

### Enhanced Behavior (Structured Evidence)
Agent returns JSON with categorized evidence:

```json
{
  "type": "research_complete",
  "phase": "research",
  "research_findings": {
    "user_exits": [
      {
        "name": "INVGetSupplyCorrectionsUE",
        "interface": "com.yantra.yfs.japi.ue.INVGetSupplyCorrectionsUE",
        "purpose": "Customize supply details during availability inquiry",
        "context": "Called when there is need to customize Supply details. Supports order-specific logic",
        "key_method": "correctSupply(YFSEnvironment env, Document inXML, Document outXML)",
        "related_apis": ["getATP", "findItemSupply"],
        "evidence_source": "Sterling API Documentation v10.2"
      },
      {
        "name": "INVGETInventoryUE",
        "interface": "com.yantra.yfs.japi.ue.INVGETInventoryUE",
        "purpose": "Customize inventory retrieval",
        "context": "Allows filtering/modification of inventory records",
        "evidence_source": "Sterling API Documentation v10.2"
      }
    ],
    "apis": [
      {
        "name": "getATP",
        "method": "public Document getATP(Document inXML)",
        "parameters": {
          "ItemID": "required - Which SKU",
          "OrganizationCode": "required - Enterprise code",
          "ShipNode": "optional - Filter to specific warehouse",
          "SupplyType": "optional - ONHAND, INTRANSIT, PO, etc",
          "RequiredQty": "optional - Minimum threshold"
        },
        "supply_types_considered": ["ONHAND", "INTRANSIT", "PO", "HELD"],
        "evidence_source": "Sterling getATP API Schema"
      }
    ],
    "database_schemas": [
      {
        "table": "YFS_INVENTORY_SUPPLY",
        "purpose": "Stores supply records for items at nodes",
        "key_columns": {
          "INVENTORY_ITEM_KEY": "FK to item",
          "SHIPNODE_KEY": "FK to warehouse node",
          "SUPPLY_TYPE": "ONHAND, INTRANSIT, PO, HELD, etc",
          "QUANTITY": "Available qty",
          "ETA": "Expected arrival date",
          "SUPPLY_REFERENCE_TYPE": "PO, ASN, etc",
          "SUPPLY_REFERENCE": "PO number, ASN number"
        },
        "evidence_source": "Sterling Knowledge Graph"
      },
      {
        "table": "YFS_SHIP_NODE",
        "purpose": "Warehouse/node definitions",
        "key_columns": {
          "SHIPNODE_KEY": "Primary key",
          "SHIP_NODE": "Node identifier (Aurora, etc)",
          "OWNER_KEY": "Organization"
        },
        "evidence_source": "Sterling Knowledge Graph"
      }
    ],
    "patterns": [
      {
        "pattern_name": "Supply Correction During Availability",
        "description": "Intercept getATP call, inject custom supply from external system",
        "when_used": "When source system has reliable supply data Sterling doesn't have",
        "implementation": "Implement INVGetSupplyCorrectionsUE, called automatically by getATP",
        "risk": "Slow UE execution could impact ATP response time",
        "evidence_source": "Sterling Best Practices Guide"
      },
      {
        "pattern_name": "Bulk Supply Load Then Adjust",
        "description": "Batch load supply via loadInventoryMismatch, then use UE for validation",
        "when_used": "When migrating large amounts of inventory data",
        "evidence_source": "Sterling Supply Management Guide"
      }
    ],
    "configuration_items": [
      {
        "name": "ATP Rules",
        "location": "Applications Manager > Inventory Rules > ATP Rules",
        "what_to_configure": "Which supply types contribute to ATP calculation",
        "must_include": "INTRANSIT must be marked as contributing to ATP",
        "evidence_source": "Sterling Configuration Guide"
      },
      {
        "name": "User Exit Registration",
        "location": "Applications Manager > Process Modeling > User Exits",
        "what_to_configure": "Register INVGetSupplyCorrectionsUE implementation class",
        "evidence_source": "Sterling Administrator Guide"
      }
    ],
    "corrupted_data_scenarios": [
      {
        "scenario": "YFS_INVENTORY_SUPPLY has stale/incorrect records",
        "symptom": "getATP returns incorrect ATP values",
        "mitigation_options": [
          "Archive corrupt records to history table before UE runs",
          "Have UE return Hide=Y attribute for corrupt supplies",
          "Replace specific supply types only (leave others untouched)"
        ]
      }
    ]
  },
  "critical_unknowns": [
    "Which specific inventory operation needs correction? (reserve, release, adjust)",
    "What is the external PO system's API/data format?",
    "How should corrupt vs corrected data be distinguished?",
    "When should INTRANSIT supply become available? (immediately vs after approval)"
  ],
  "clarification_questions": [
    {
      "id": 1,
      "question": "Based on the INVGetSupplyCorrectionsUE user exits I found, which inventory operation are you targeting for PO system integration?",
      "context": "I found 2 primary user exits: INVGetSupplyCorrectionsUE (called during getATP) and INVGETInventoryUE (for inventory retrieval). For PO data injection, INVGetSupplyCorrectionsUE is the right choice.",
      "evidence_reference": "user_exits[0]",
      "expected_answers": [
        "getATP correction (real-time supply correction during availability inquiry)",
        "Batch load (bulk migration of PO supply)"
      ],
      "follow_up_condition": "If user chooses 'getATP correction' ask about PO system API"
    },
    {
      "id": 2,
      "question": "What is your PO system's API interface? This affects how your UE will fetch supply data.",
      "context": "The UE will need to call external system during availability inquiry. Options: REST API, SOAP, database query, file import",
      "expected_answers": [
        "REST API (requires HTTP client, retry logic)",
        "SOAP web service (requires WSDL/stubs)",
        "Direct database query (requires network DB connection)",
        "Scheduled file import (pre-load from CSV)"
      ],
      "follow_up_condition": "If REST → ask about timeouts/fallback; if database → ask about connection pooling"
    },
    {
      "id": 3,
      "question": "How should the UE handle corrupted existing supply records in YFS_INVENTORY_SUPPLY?",
      "context": "You mentioned Aurora warehouse inventory is corrupted. The UE can: (1) Hide corrupt records via Hide=Y attribute, (2) Replace specific supply types only, (3) Assume records are cleaned before UE runs",
      "expected_answers": [
        "Hide corrupt records (UE returns Hide=Y)",
        "Replace specific supply types only (e.g., only replace INTRANSIT)",
        "Assume records cleaned beforehand"
      ],
      "follow_up_condition": "If 'Hide corrupt' → ask about data retention; if 'Replace types' → ask which types"
    }
  ],
  "checkpoint_id": "research-20250914-xyz123"
}
```

---

## 2. RESEARCH EVIDENCE DISPLAY COMPONENT

### Component: `ResearchEvidence.tsx` (NEW)

**Purpose**: Display research findings in expandable, organized evidence cards

**UI Layout**:
```
┌─────────────────────────────────────────────────────────────┐
│ RESEARCH FINDINGS                                      [↓ Hide] │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 📘 USER EXITS (2 found)                              [expand] │
│ ├─ INVGetSupplyCorrectionsUE                                 │
│ │   Purpose: Customize supply during availability inquiry   │
│ │   Method: correctSupply(YFSEnvironment env, ...)          │
│ │   Called by: getATP API                                   │
│ │   Related APIs: getATP, findItemSupply                    │
│ │                                                             │
│ ├─ INVGETInventoryUE                                         │
│ │   Purpose: Customize inventory retrieval                   │
│
│ 🗄️  DATABASE SCHEMAS (2 relevant)                    [expand] │
│ ├─ YFS_INVENTORY_SUPPLY                                      │
│ │   INVENTORY_ITEM_KEY → Item reference                      │
│ │   SHIPNODE_KEY → Warehouse node                            │
│ │   SUPPLY_TYPE → ONHAND, INTRANSIT, PO, HELD               │
│ │   QUANTITY, ETA, SUPPLY_REFERENCE                          │
│ │                                                             │
│ ├─ YFS_SHIP_NODE                                             │
│ │   SHIP_NODE → Node ID (Aurora)                             │
│ │   OWNER_KEY → Organization                                 │
│
│ ⚙️  CONFIGURATION ITEMS (2 required)                 [expand] │
│ ├─ ATP Rules Configuration                                   │
│ │   Location: Applications Manager > Inventory Rules         │
│ │   Must do: Mark INTRANSIT supply type as contributing      │
│ │                                                             │
│ ├─ User Exit Registration                                    │
│ │   Location: Applications Manager > Process Modeling        │
│ │   Must do: Register your implementation class              │
│
│ 🔧 PATTERNS (Supply correction during availability)  [expand]│
│ ├─ Real-time correction via UE intercept                     │
│ │   Pros: Live data from external system                     │
│ │   Cons: UE latency impacts getATP response time            │
│
│ ⚠️  KNOWN ISSUES (1 relevant)                        [expand] │
│ ├─ Corrupted supply in Aurora warehouse                      │
│ │   Mitigation: Hide corrupt records OR replace by type      │
│
└─────────────────────────────────────────────────────────────┘
```

**Implementation**:
```typescript
// frontend/src/components/ResearchEvidence.tsx
export interface ResearchFinding {
  userExits: Array<{
    name: string;
    interface: string;
    purpose: string;
    keyMethod: string;
    relatedApis: string[];
    context: string;
  }>;
  apis: Array<{
    name: string;
    method: string;
    parameters: Record<string, string>;
    supplyTypesConsidered: string[];
  }>;
  databaseSchemas: Array<{
    table: string;
    purpose: string;
    keyColumns: Record<string, string>;
  }>;
  patterns: Array<{
    patternName: string;
    description: string;
    whenUsed: string;
    implementation: string;
    risk: string;
  }>;
  configurationItems: Array<{
    name: string;
    location: string;
    whatToConfigure: string;
    mustInclude: string;
  }>;
  corruptedDataScenarios: Array<{
    scenario: string;
    symptom: string;
    mitigationOptions: string[];
  }>;
}

interface ResearchEvidenceProps {
  findings: ResearchFinding;
  isExpanded?: boolean;
  onToggle?: (expanded: boolean) => void;
}

export default function ResearchEvidence({ findings, isExpanded = true, onToggle }: ResearchEvidenceProps) {
  const [expanded, setExpanded] = useState(isExpanded);
  const [activeSection, setActiveSection] = useState<string | null>(null);

  const sections = [
    { id: "user-exits", title: "📘 USER EXITS", icon: "🔧", count: findings.userExits.length },
    { id: "apis", title: "📡 APIs", icon: "⚡", count: findings.apis.length },
    { id: "schemas", title: "🗄️  DATABASE SCHEMAS", icon: "💾", count: findings.databaseSchemas.length },
    { id: "patterns", title: "🔄 PATTERNS", icon: "📊", count: findings.patterns.length },
    { id: "config", title: "⚙️  CONFIGURATION", icon: "🔑", count: findings.configurationItems.length },
    { id: "issues", title: "⚠️  KNOWN ISSUES", icon: "🚨", count: findings.corruptedDataScenarios.length },
  ];

  return (
    <div className="bg-slate-50 dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700 p-4 mb-6">
      <button
        onClick={() => {
          setExpanded(!expanded);
          onToggle?.(!expanded);
        }}
        className="w-full flex items-center justify-between font-semibold text-slate-900 dark:text-white"
      >
        <span>📋 Research Findings</span>
        <span>{expanded ? "↓ Hide" : "→ Show"}</span>
      </button>

      {expanded && (
        <div className="mt-4 space-y-3">
          {sections.map((section) => (
            <div key={section.id} className="border border-slate-200 dark:border-slate-600 rounded">
              <button
                onClick={() => setActiveSection(activeSection === section.id ? null : section.id)}
                className="w-full flex items-center justify-between p-3 hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors"
              >
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  {section.title} <span className="text-xs text-slate-500">({section.count})</span>
                </span>
                <span>{activeSection === section.id ? "↑" : "↓"}</span>
              </button>

              {activeSection === section.id && (
                <div className="border-t border-slate-200 dark:border-slate-600 p-3 bg-white dark:bg-slate-900 space-y-3">
                  {renderSectionContent(section.id, findings)}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function renderSectionContent(sectionId: string, findings: ResearchFinding) {
  // Returns JSX for each section (user exits, APIs, schemas, etc)
  // See detailed implementation below
}
```

---

## 3. CLARIFICATION QUESTION FLOW WITH EVIDENCE

### Current ClarificationQuestion Component (Static)
```
┌─────────────────────────────────────┐
│ Q1 / 3                              │
├─────────────────────────────────────┤
│ Which specific operation?             │
│                                       │
│ [Text input]                          │
│ [Next] [Skip]                         │
└─────────────────────────────────────┘
```

### Enhanced ClarificationQuestion Component (Evidence-Grounded)
```
┌────────────────────────────────────────────────────────────────────┐
│ CLARIFICATION QUESTIONS                                     Q1 of 3 │
├────────────────────────────────────────────────────────────────────┤
│                                                                    │
│ Based on the INVGetSupplyCorrectionsUE user exits I found, which  │
│ inventory operation are you targeting for PO system integration?  │
│                                                                    │
│ WHAT I FOUND:                                          [Show more] │
│ ┌──────────────────────────────────────────────────────────────┐ │
│ │ I discovered 2 primary user exits:                           │ │
│ │ • INVGetSupplyCorrectionsUE - Called during getATP           │ │
│ │   Purpose: "Customize supply details during availability     │ │
│ │   inquiry"                                                   │ │
│ │ • INVGETInventoryUE - For general inventory retrieval        │ │
│ │                                                               │ │
│ │ For your use case (PO data injection), the INVGetSupply...  │ │
│ │ is the right choice.                                         │ │
│ └──────────────────────────────────────────────────────────────┘ │
│                                                                    │
│ EXPECTED ANSWERS:                                                 │
│ ○ getATP correction (real-time during availability inquiry)       │
│ ○ Batch load (bulk migration of PO supply via API)               │
│ ○ Inventory replacement (update existing records)                │
│                                                                    │
│ Your answer: [○ getATP correction                            ▼] │
│                                                                    │
│ WHAT HAPPENS NEXT:                                                │
│ If you choose "getATP correction" I'll ask about your PO         │
│ system's API interface (REST, SOAP, database, etc)               │
│                                                                    │
│ [← Back] [Next →]                                                │
└────────────────────────────────────────────────────────────────────┘
```

**Implementation - Enhanced ClarificationQuestion.tsx**:

```typescript
export interface EnhancedClarification {
  id: number;
  question: string;
  context: string;                    // NEW: What agent found
  evidenceReference?: string;          // Reference to research findings
  expectedAnswers: Array<{
    label: string;
    description: string;
    nextQuestion?: number;             // Conditional next Q
    followUpTrigger?: string;
  }>;
  whatHappensNext?: string;           // NEW: Explain follow-up logic
}

interface ClarificationQuestionProps {
  clarification: EnhancedClarification;
  questionIndex: number;
  totalQuestions: number;
  userAnswers: Record<number, string>;  // Track all answers so far
  onAnswer: (answer: string) => void;
  onBack?: () => void;
  isLoading?: boolean;
}

export default function ClarificationQuestion({
  clarification,
  questionIndex,
  totalQuestions,
  userAnswers,
  onAnswer,
  onBack,
  isLoading,
}: ClarificationQuestionProps) {
  const [selectedAnswer, setSelectedAnswer] = useState("");
  const [showEvidence, setShowEvidence] = useState(false);

  return (
    <div className="bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-700 p-6 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-semibold text-slate-900 dark:text-white">
          Clarification Questions
        </h3>
        <span className="text-sm text-slate-600 dark:text-slate-400">
          Q{questionIndex + 1} of {totalQuestions}
        </span>
      </div>

      {/* Progress bar */}
      <div className="w-full bg-slate-200 dark:bg-slate-700 rounded-full h-2">
        <div
          className="bg-purple-600 h-2 rounded-full transition-all"
          style={{ width: `${((questionIndex + 1) / totalQuestions) * 100}%` }}
        />
      </div>

      {/* Main question */}
      <div>
        <p className="text-base font-medium text-slate-900 dark:text-white mb-2">
          {clarification.question}
        </p>
      </div>

      {/* Evidence context */}
      {clarification.context && (
        <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded p-3">
          <div className="flex gap-2">
            <span className="text-blue-600 dark:text-blue-400 font-semibold">💡 What I found:</span>
            <button
              onClick={() => setShowEvidence(!showEvidence)}
              className="text-blue-600 dark:text-blue-400 hover:underline text-sm"
            >
              {showEvidence ? "Hide" : "Show"} details
            </button>
          </div>
          {showEvidence && (
            <p className="text-sm text-slate-700 dark:text-slate-300 mt-2">
              {clarification.context}
            </p>
          )}
        </div>
      )}

      {/* Expected answers (radio/select) */}
      {clarification.expectedAnswers.length > 0 && (
        <div>
          <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-3">
            Your answer:
          </label>
          <div className="space-y-2">
            {clarification.expectedAnswers.map((answer, idx) => (
              <label
                key={idx}
                className="flex items-start gap-3 p-3 border border-slate-200 dark:border-slate-600 rounded hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer transition-colors"
              >
                <input
                  type="radio"
                  name="answer"
                  value={answer.label}
                  checked={selectedAnswer === answer.label}
                  onChange={(e) => setSelectedAnswer(e.target.value)}
                  className="mt-1"
                />
                <div>
                  <p className="font-medium text-slate-900 dark:text-white">{answer.label}</p>
                  {answer.description && (
                    <p className="text-sm text-slate-600 dark:text-slate-400">{answer.description}</p>
                  )}
                </div>
              </label>
            ))}
          </div>
        </div>
      )}

      {/* What happens next */}
      {clarification.whatHappensNext && selectedAnswer && (
        <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded p-3">
          <p className="text-sm text-amber-900 dark:text-amber-100">
            <span className="font-semibold">→ Next:</span> {clarification.whatHappensNext}
          </p>
        </div>
      )}

      {/* Buttons */}
      <div className="flex gap-3 justify-between pt-4">
        <button
          onClick={onBack}
          disabled={questionIndex === 0 || isLoading}
          className="px-4 py-2 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 rounded hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          ← Back
        </button>
        <div className="flex gap-3">
          <button
            onClick={() => onAnswer("")}
            disabled={isLoading}
            className="px-4 py-2 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 rounded hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50"
          >
            Skip for now
          </button>
          <button
            onClick={() => onAnswer(selectedAnswer)}
            disabled={!selectedAnswer || isLoading}
            className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isLoading ? "..." : questionIndex === totalQuestions - 1 ? "Generate Code" : "Next →"}
          </button>
        </div>
      </div>
    </div>
  );
}
```

---

## 4. DYNAMIC QUESTION FLOW

### Current: Linear Q&A
```
Q1 (generic) → User answers
Q2 (generic) → User answers
Q3 (generic) → User answers
Generate Code
```

### Enhanced: Dynamic Conditional Q&A
```
Q1: "Which operation?" 
    → If answer = "getATP correction"
        → Q2: "What's your PO system API?"
    → If answer = "Batch load"
        → Q2: "Which supply types to update?"

Q2: "PO system API?"
    → If answer = "REST API"
        → Q3: "How to handle timeouts?"
    → If answer = "Database query"
        → Q3: "Connection pooling or direct?"

Q3: Varies based on Q2 answer
    Then: Generate Code
```

**Implementation in Route Handler**:

```typescript
// frontend/src/app/api/code-generation/route.ts

interface DynamicQuestion {
  id: number;
  question: string;
  context: string;
  expectedAnswers: Array<{
    label: string;
    description: string;
    nextQuestionId?: number;  // Conditional branching
    followUpTrigger?: string;
  }>;
  whatHappensNext: string;
}

function generateDynamicNextQuestion(
  currentQuestionId: number,
  userAnswer: string,
  researchFindings: ResearchFinding,
  previousAnswers: Record<number, string>
): DynamicQuestion | null {
  // Logic tree for conditional questions

  if (currentQuestionId === 1 && userAnswer === "getATP correction") {
    // They chose getATP correction → ask about PO API
    return {
      id: 2,
      question: "What is your PO system's API interface? This affects how your UE will fetch supply data.",
      context: "The UE will be called during every getATP request, so the API must be lightweight and reliable. Options include REST (HTTP), SOAP (WebService), direct database query, or scheduled file import.",
      expectedAnswers: [
        {
          label: "REST API",
          description: "HTTP endpoints - requires HTTP client, retry logic, circuit breaker",
          nextQuestionId: 3,
          followUpTrigger: "rest_api_selected"
        },
        {
          label: "SOAP web service",
          description: "WSDL/stubs - requires JAX-WS, WSDL parsing",
          nextQuestionId: 3
        },
        {
          label: "Direct database query",
          description: "Network database connection - requires JDBC, connection pooling",
          nextQuestionId: 3
        },
        {
          label: "Scheduled file import",
          description: "Pre-load data periodically - no real-time integration",
          nextQuestionId: null
        }
      ],
      whatHappensNext: "I'll ask about error handling strategy for your API choice."
    };
  }

  if (currentQuestionId === 2 && previousAnswers[1] === "getATP correction") {
    // Asked about API, now ask about error handling
    if (userAnswer === "REST API") {
      return {
        id: 3,
        question: "How should the UE handle PO system unavailability? REST calls can timeout or fail.",
        context: "Options: (1) Fail fast - return error, (2) Circuit breaker - stop calling after N failures, (3) Fallback - return existing Sterling supply, (4) Async cache - pre-cache PO data",
        expectedAnswers: [
          {
            label: "Fail fast - throw exception on API error",
            description: "getATP fails if PO system unreachable - high risk"
          },
          {
            label: "Circuit breaker - stop calling after N failures",
            description: "Protect PO system; use cached supply fallback"
          },
          {
            label: "Fallback to existing Sterling supply",
            description: "If PO API fails, return whatever exists in YFS_INVENTORY_SUPPLY"
          },
          {
            label: "Async cache - pre-fetch daily",
            description: "Cache PO data in YFS_TEMP_SUPPLY, UE reads cache not live API"
          }
        ],
        whatHappensNext: "I'll ask about corrupt data handling strategy, then generate your complete implementation."
      };
    }
    // ... similar logic for other API types
  }

  // ... more conditional branches

  return null;
}
```

---

## 5. CODE GENERATION PHASE (Unchanged - Full Production Code)

After all clarifications answered, agent generates **actual production-quality code** (not skeleton):

```java
package com.yantra.yfs.ext.inventory;

import com.yantra.yfs.japi.ue.INVGetSupplyCorrectionsUE;
import com.yantra.yfs.core.YFCObject;
import com.yantra.yfs.core.exception.YFCException;
import com.yantra.yfs.core.YFSEnvironment;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;
import java.util.List;
import java.util.logging.Logger;
import java.util.logging.Level;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.concurrent.TimeoutException;

/**
 * Supply Correction UE for integrating external PO system supply data
 * into Sterling during getATP calls.
 * 
 * Handles Aurora warehouse inventory corrections by:
 * 1. Intercepting getATP requests
 * 2. Calling external PO system REST API
 * 3. Injecting INTRANSIT supply with proper ETA
 * 4. Hiding corrupted existing supply records
 */
public class INVAuroraSupplyCorrectionsUE implements INVGetSupplyCorrectionsUE {
    
    private static final Logger logger = Logger.getLogger(INVAuroraSupplyCorrectionsUE.class.getName());
    
    // Configuration (from system properties or config file)
    private static final String PO_SYSTEM_API_URL = System.getProperty("aurora.po.system.api.url", 
        "https://posystem.company.com/api/v1/inbound-pos");
    private static final int API_TIMEOUT_MS = 2000;
    private static final int CIRCUIT_BREAKER_THRESHOLD = 5;
    private static final String AURORA_WAREHOUSE = "AURORA-WH";
    
    private CircuitBreaker poSystemCircuitBreaker;
    private POSystemClient poSystemClient;
    
    public INVAuroraSupplyCorrectionsUE() {
        this.poSystemClient = new RestPOSystemClient(PO_SYSTEM_API_URL, API_TIMEOUT_MS);
        this.poSystemCircuitBreaker = new CircuitBreaker(CIRCUIT_BREAKER_THRESHOLD);
    }
    
    @Override
    public void correctSupply(YFSEnvironment env, Document inXML, Document outXML) 
            throws YFCException {
        
        try {
            // Parse input: ItemID, ShipNode, OrderHeaderKey (optional)
            Element inRoot = inXML.getDocumentElement();
            String itemID = inRoot.getAttribute("ItemID");
            String shipNode = inRoot.getAttribute("ShipNode");
            String orderHeaderKey = inRoot.getAttribute("OrderHeaderKey");
            
            logger.log(Level.FINE, "Correcting supply for item=" + itemID + 
                ", node=" + shipNode + ", order=" + orderHeaderKey);
            
            // Only process for Aurora warehouse
            if (!shipNode.equals(AURORA_WAREHOUSE)) {
                logger.log(Level.FINE, "Skipping non-Aurora node: " + shipNode);
                return;
            }
            
            // Initialize output root
            Element outRoot = outXML.getDocumentElement();
            
            // Step 1: Try to fetch PO data from external system
            List<POLineItem> poItems = null;
            try {
                if (poSystemCircuitBreaker.isOpen()) {
                    logger.log(Level.WARNING, "Circuit breaker open, using fallback supply");
                    // Fallback: return existing Sterling supply untouched
                    copyExistingSupply(inXML, outXML);
                    return;
                }
                
                poItems = poSystemClient.fetchInboundPOs(itemID, API_TIMEOUT_MS);
                poSystemCircuitBreaker.recordSuccess();
                
            } catch (TimeoutException e) {
                logger.log(Level.WARNING, "PO system API timeout: " + e.getMessage());
                poSystemCircuitBreaker.recordFailure();
                // Fallback to existing supply
                copyExistingSupply(inXML, outXML);
                return;
                
            } catch (Exception e) {
                logger.log(Level.SEVERE, "Error fetching PO data: " + e.getMessage(), e);
                poSystemCircuitBreaker.recordFailure();
                throw new YFCException("Failed to correct supply: " + e.getMessage());
            }
            
            // Step 2: Hide corrupted existing supply (from input)
            NodeList existingSupplies = inRoot.getElementsByTagName("Supply");
            for (int i = 0; i < existingSupplies.getLength(); i++) {
                Element supplyElem = (Element) existingSupplies.item(i);
                Element hideElem = outXML.createElement("Supply");
                hideElem.setAttribute("ItemID", itemID);
                hideElem.setAttribute("ShipNode", shipNode);
                hideElem.setAttribute("SupplyType", supplyElem.getAttribute("SupplyType"));
                hideElem.setAttribute("Hide", "Y");  // Hide corrupt records
                outRoot.appendChild(hideElem);
                logger.log(Level.FINE, "Marked corrupt supply hidden: " + 
                    supplyElem.getAttribute("SupplyType"));
            }
            
            // Step 3: Inject INTRANSIT supply from PO system
            if (poItems != null && !poItems.isEmpty()) {
                for (POLineItem poLine : poItems) {
                    Element newSupply = outXML.createElement("Supply");
                    newSupply.setAttribute("ItemID", itemID);
                    newSupply.setAttribute("ShipNode", shipNode);
                    newSupply.setAttribute("SupplyType", "INTRANSIT");
                    newSupply.setAttribute("Quantity", String.valueOf(poLine.getQuantity()));
                    newSupply.setAttribute("ETA", formatDateForSterling(poLine.getExpectedArrivalDate()));
                    newSupply.setAttribute("SupplyReferenceType", "PO");
                    newSupply.setAttribute("SupplyReference", poLine.getPoNumber());
                    newSupply.setAttribute("ReferenceType", "PO");
                    newSupply.setAttribute("Reference", poLine.getPoLineNumber());
                    
                    // Optional: order-specific hiding
                    if (shouldHideForOrder(poLine, orderHeaderKey)) {
                        newSupply.setAttribute("Hide", "Y");
                        logger.log(Level.FINE, "Hidden supply for order: " + orderHeaderKey);
                    }
                    
                    outRoot.appendChild(newSupply);
                    logger.log(Level.INFO, "Injected INTRANSIT supply: PO=" + poLine.getPoNumber() + 
                        ", qty=" + poLine.getQuantity() + ", ETA=" + poLine.getExpectedArrivalDate());
                }
            } else {
                logger.log(Level.WARNING, "No PO data found for item: " + itemID);
            }
            
        } catch (Exception e) {
            logger.log(Level.SEVERE, "Unexpected error in supply correction: " + e.getMessage(), e);
            throw new YFCException("Supply correction failed", e);
        }
    }
    
    private void copyExistingSupply(Document inXML, Document outXML) {
        // Fallback: copy existing supply from input to output (no changes)
        Element inRoot = inXML.getDocumentElement();
        Element outRoot = outXML.getDocumentElement();
        NodeList supplies = inRoot.getElementsByTagName("Supply");
        for (int i = 0; i < supplies.getLength(); i++) {
            Element supply = (Element) supplies.item(i);
            Element copy = outXML.createElement("Supply");
            // Copy all attributes
            for (int j = 0; j < supply.getAttributes().getLength(); j++) {
                copy.setAttribute(
                    supply.getAttributes().item(j).getNodeName(),
                    supply.getAttributes().item(j).getNodeValue()
                );
            }
            outRoot.appendChild(copy);
        }
    }
    
    private String formatDateForSterling(java.util.Date date) {
        return new java.text.SimpleDateFormat("yyyy-MM-dd").format(date);
    }
    
    private boolean shouldHideForOrder(POLineItem poLine, String orderHeaderKey) {
        // Order-specific logic: hide supply for certain orders if needed
        // Customize based on your business rules
        return false;  // By default, don't hide
    }
}

// Supporting classes (would be in separate files)
interface POSystemClient {
    List<POLineItem> fetchInboundPOs(String itemID, int timeoutMs) throws Exception;
}

class RestPOSystemClient implements POSystemClient {
    private String apiUrl;
    private int timeoutMs;
    
    public RestPOSystemClient(String apiUrl, int timeoutMs) {
        this.apiUrl = apiUrl;
        this.timeoutMs = timeoutMs;
    }
    
    @Override
    public List<POLineItem> fetchInboundPOs(String itemID, int timeoutMs) throws Exception {
        // REST API call implementation
        // Returns PO data from external system
        // Includes retry logic, timeout handling, JSON parsing
        // ... (implementation details)
        return new java.util.ArrayList<>();
    }
}

class CircuitBreaker {
    private int failureThreshold;
    private int failureCount = 0;
    private boolean open = false;
    private long lastFailureTime = 0;
    
    public CircuitBreaker(int threshold) {
        this.failureThreshold = threshold;
    }
    
    public boolean isOpen() {
        if (open && System.currentTimeMillis() - lastFailureTime > 60000) {
            // Reset after 1 minute
            open = false;
            failureCount = 0;
        }
        return open;
    }
    
    public void recordFailure() {
        failureCount++;
        lastFailureTime = System.currentTimeMillis();
        if (failureCount >= failureThreshold) {
            open = true;
        }
    }
    
    public void recordSuccess() {
        failureCount = 0;
        open = false;
    }
}

class POLineItem {
    private String poNumber;
    private String poLineNumber;
    private String itemID;
    private int quantity;
    private java.util.Date expectedArrivalDate;
    
    // Getters...
}
```

---

## 6. SYSTEM PROMPT ENHANCEMENTS

### Research Phase System Prompt
```
RESEARCH PHASE - STRUCTURED EVIDENCE DISCOVERY

When user requests code generation:

1. RESEARCH - Call all available tools to gather:
   - User exits (applicable to request)
   - API signatures, parameters, return types
   - Database schemas, table structures
   - Design patterns (when/how to use)
   - Configuration requirements
   - Known issues/gotchas

2. STRUCTURE YOUR FINDINGS in this JSON format:
{
  "userExits": [...]           // Relevant user exits
  "apis": [...]                // API definitions
  "databaseSchemas": [...]     // Table schemas
  "patterns": [...]            // Design patterns
  "configurationItems": [...]  // Config needed
  "corruptedDataScenarios": [] // Known issues
}

3. IDENTIFY CRITICAL UNKNOWNS - Ask only about:
   - Design decisions (which operation? error handling style?)
   - Integration details (external system API format?)
   - Scope/constraints (timing? data retention?)
   - Ambiguities tools cannot resolve

IMPORTANT: Never ask about what a tool can answer. Ground every question in research.

Example:
✗ Wrong: "What is INVGetSupplyCorrectionsUE?"     (tool can answer this)
✓ Right: "I found INVGetSupplyCorrectionsUE is called during getATP. Based on that, 
          should your UE fetch PO data synchronously (real-time) or asynchronously 
          (pre-cached)?"  (grounded in finding + asks for design decision)
```

### Clarification Phase System Prompt
```
CLARIFICATION PHASE - DYNAMIC Q&A WITH CONDITIONAL FOLLOW-UPS

Objective: Ask 3-4 clarifying questions, each grounded in research findings.
Support dynamic follow-ups based on user answers.

For each question:
1. Reference research finding (e.g., "I found INVGetSupplyCorrectionsUE is...")
2. Explain why this matters (e.g., "This affects performance, error handling...")
3. Provide context options from research
4. Decide next question based on answer

Example flow:
Q1: "Which operation: getATP correction (synchronous) or batch load (async)?"
    If answer = getATP correction:
        Q2: "How should the UE handle PO system API failures? (fail-fast, circuit-breaker, fallback)"
        If answer = circuit-breaker:
            Q3: "Configure circuit breaker threshold: N failures before opening?"
    If answer = batch load:
        Q2: "Which supply types to update?"

After all Qs answered → Generate full production code using all context.
```

---

## 7. STATE MANAGEMENT CHANGES

### Enhanced code-generation-store.ts
```typescript
interface EnhancedCodeGenerationStore {
  // Existing
  session: CodeGenerationSession | null;
  messages: Message[];
  
  // NEW: Research evidence
  researchFindings: ResearchFinding | null;
  
  // NEW: Enhanced clarifications with user answers history
  clarifications: Array<{
    question: string;
    context: string;           // What agent found
    expectedAnswers: string[];
    userAnswer: string;        // Track full answer
    questionId: number;        // For conditional branching
  }>;
  
  // NEW: Dynamic question state
  currentQuestionId: number;
  nextDynamicQuestion: EnhancedClarification | null;
  
  // Actions
  setResearchFindings: (findings: ResearchFinding) => void;
  addEnhancedClarification: (q: EnhancedClarification, userAnswer: string) => void;
  setNextDynamicQuestion: (q: EnhancedClarification | null) => void;
}
```

---

## 8. COMPONENT TREE

```
CodeGenerationInterface
├── ResearchEvidence              (NEW - show findings after research phase)
│   ├── UserExitsCard
│   ├── APIsCard
│   ├── DatabaseSchemasCard
│   ├── PatternsCard
│   ├── ConfigurationItemsCard
│   └── KnownIssuesCard
│
├── ClarificationQuestion         (MODIFIED - add evidence context)
│   ├── Question text (grounded in research)
│   ├── Evidence context (collapsible)
│   ├── Expected answers (radio/select)
│   ├── What happens next (conditional preview)
│   └── Navigation buttons
│
├── CodeBlockDisplay             (unchanged)
│   └── Generated production code with syntax highlighting
│
└── ApprovalModal               (unchanged)
    └── Code review + approve/deny
```

---

## 9. CONVERSATION FLOW EXAMPLE

### User Input
```
"I want to ingest supply information from an external system via supply 
corrections UE. My local Sterling inventory is corrupted for an internal 
Aurora warehouse. I plan to customize INVGetSupplyCorrectionsUE. My external 
system is a PO system that allows me to fetch sku, qty, expected arrival 
date from a given PO inbound to the warehouse. I want to add Intransit 
supply into Sterling and let that inventory become available as part of 
getATP API."
```

### Phase 1: Research (Agent performs discovery)
Agent calls tools → Returns structured evidence:
- User exits: INVGetSupplyCorrectionsUE, INVGETInventoryUE
- APIs: getATP, findItemSupply, loadInventoryMismatch
- Schemas: YFS_INVENTORY_SUPPLY, YFS_SHIP_NODE
- Patterns: Real-time correction via UE, batch load then adjust
- Config items: ATP rules, user exit registration
- Issues: Corrupted supply handling options

### Phase 2: Display Research Evidence
UI shows collapsible cards with all findings

### Phase 3: Clarification Questions (Dynamic)

**Q1** (with evidence):
```
Based on INVGetSupplyCorrectionsUE I found (called during getATP), 
which approach?
- getATP correction (real-time during availability)
- Batch load (bulk migration)

What happens next: If you choose getATP, I'll ask about your PO system 
API interface (REST, SOAP, database, file).
```

User answers: "getATP correction"

**Q2** (conditional, with evidence):
```
I found your UE will be called frequently during getATP. Your PO system 
must be reliable. What's your API interface?
- REST API (HTTP, requires retry/timeout logic)
- SOAP (WebService, requires WSDL)
- Database query (direct access, requires connection pooling)
- File import (pre-load, no real-time integration)

What happens next: I'll ask about error handling for your API choice.
```

User answers: "REST API"

**Q3** (conditional):
```
REST APIs can timeout or fail. How should the UE handle PO system 
unavailability?
- Fail fast (throw exception - high risk)
- Circuit breaker (protect PO system)
- Fallback (use existing Sterling supply)
- Async cache (pre-fetch daily)

What happens next: I'll ask about corrupted data, then generate your 
complete implementation with production-grade error handling.
```

User answers: "Circuit breaker"

**Q4**:
```
You mentioned Aurora warehouse inventory is corrupted. How should the UE 
handle existing supply?
- Hide corrupt records (return Hide=Y)
- Replace specific types only (e.g., only replace INTRANSIT)
- Assume pre-cleaned (don't modify existing)

What happens next: I'll generate your complete UE implementation with all 
context applied.
```

User answers: "Hide corrupt records"

### Phase 4: Code Generation
Agent generates **full production-quality code**:
- Complete INVGetSupplyCorrectionsUE implementation
- Circuit breaker pattern for API resilience
- Error handling matching user's choices
- Logging, validation, documentation
- Supporting classes (RestPOSystemClient, CircuitBreaker)
- Ready to compile and deploy to Sterling

---

## 10. FILES TO CREATE/MODIFY

### New Files
| File | Purpose | Lines |
|------|---------|-------|
| `frontend/src/components/ResearchEvidence.tsx` | Display research findings in cards | 400 |
| `frontend/src/types/research.ts` | TypeScript interfaces for evidence | 100 |

### Modified Files
| File | Changes | Lines |
|------|---------|-------|
| `frontend/src/components/ClarificationQuestion.tsx` | Add evidence context, expected answers, what-happens-next | +150 |
| `frontend/src/app/api/code-generation/route.ts` | Structure research output, implement dynamic Q generation | +300 |
| `frontend/src/store/code-generation-store.ts` | Add research findings, enhanced clarifications | +50 |
| `frontend/src/components/CodeGenerationInterface.tsx` | Render ResearchEvidence, pass evidence to ClarificationQuestion | +50 |

### Total Impact
- **New Components**: 1 (ResearchEvidence)
- **Modified Components**: 3
- **New Types**: 1
- **Total New Lines**: ~900
- **Integration Points**: Research phase output structure, Clarification component props

---

## 11. IMPLEMENTATION SEQUENCE

### Phase 1: Research Evidence Display (2-3 hours)
1. Create `frontend/src/types/research.ts` with evidence interfaces
2. Create `frontend/src/components/ResearchEvidence.tsx` with collapsible cards
3. Modify route.ts to structure research output as evidence JSON
4. Test: Research phase returns structured findings, UI displays them

### Phase 2: Enhanced Clarification Questions (4-5 hours)
1. Modify ClarificationQuestion.tsx to accept evidence context
2. Update system prompt for dynamic question generation
3. Implement dynamic question logic in route.ts
4. Update store to track question IDs and user answers
5. Test: Q&A flow with conditional follow-ups based on answers

### Phase 3: Integration & E2E Testing (2-3 hours)
1. Wire ResearchEvidence → ClarificationQuestion → CodeGeneration phases
2. Test full conversation flow end-to-end
3. Verify code generation receives all context (research + clarifications)
4. Test approval workflow

---

## 12. SUCCESS CRITERIA

✅ Research phase displays evidence in organized, collapsible cards  
✅ Clarification questions show evidence context inline  
✅ Questions are grounded in research findings (not generic)  
✅ Follow-up questions are conditional based on user answers  
✅ "What happens next" preview shows conditional branches  
✅ Code generation receives full context (research + all clarifications)  
✅ Generated code is production-quality (not skeleton)  
✅ Code incorporates all user answers (error handling, data handling, etc)  
✅ Users see interactive flow similar to Inventory Diagnosis screen  

---

## NOTES

1. **Code Quality**: Generated code is full production implementation, not skeleton
2. **Evidence**: All questions grounded in research (no generic questions)
3. **Interaction**: Dynamic Q&A with conditional branching (like Inventory Diagnosis)
4. **Approval**: Code is shown with context before approval (unchanged)
5. **No Impact on Approval Workflow**: Stays async, doesn't block, persists to DB

---

Does this plan align with your vision? Key areas to validate:
1. Evidence display structure (collapsible cards vs other UI)?
2. Question interactivity (conditional follow-ups feel right)?
3. Code generation (full production vs guidance)?
4. Scope (9 files total, ~900 lines, 9-11 hours effort)?
