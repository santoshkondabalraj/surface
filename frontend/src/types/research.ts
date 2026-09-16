export interface UserExit {
  name: string;
  interface: string;
  purpose: string;
  context: string;
  keyMethod: string;
  relatedApis: string[];
  evidenceSource: string;
}

export interface ApiParameter {
  [key: string]: string;
}

export interface ApiDefinition {
  name: string;
  method: string;
  parameters: ApiParameter;
  supplyTypesConsidered?: string[];
  returnType?: string;
  evidenceSource: string;
}

export interface DatabaseColumn {
  [key: string]: string;
}

export interface DatabaseSchema {
  table: string;
  purpose: string;
  keyColumns: DatabaseColumn;
  evidenceSource: string;
}

export interface DesignPattern {
  patternName: string;
  description: string;
  whenUsed: string;
  implementation: string;
  pros?: string[];
  cons?: string[];
  risk?: string;
  evidenceSource: string;
}

export interface ConfigurationItem {
  name: string;
  location: string;
  whatToConfigure: string;
  mustInclude?: string;
  evidenceSource: string;
}

export interface DataScenario {
  scenario: string;
  symptom: string;
  mitigationOptions: string[];
}

export interface ClarificationQuestionOption {
  label: string;
  description: string;
  nextQuestionId?: number;
  followUpTrigger?: string;
}

export interface EnhancedClarificationQuestion {
  id: number;
  question: string;
  context: string;
  evidenceReference?: string;
  expectedAnswers: ClarificationQuestionOption[];
  whatHappensNext?: string;
}

export interface ResearchFinding {
  userExits: UserExit[];
  apis: ApiDefinition[];
  databaseSchemas: DatabaseSchema[];
  patterns: DesignPattern[];
  configurationItems: ConfigurationItem[];
  corruptedDataScenarios: DataScenario[];
}

export interface ResearchPhaseResponse {
  type: "research_complete";
  phase: "research";
  researchFindings: ResearchFinding;
  criticalUnknowns: string[];
  clarificationQuestions: EnhancedClarificationQuestion[];
  checkpointId: string;
}
