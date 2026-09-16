"use client";

import { useState } from "react";
import type { ResearchFinding } from "@/types/research";

interface ResearchEvidenceProps {
  findings: ResearchFinding;
  isExpanded?: boolean;
  onToggle?: (expanded: boolean) => void;
}

export default function ResearchEvidence({
  findings,
  isExpanded = true,
  onToggle,
}: ResearchEvidenceProps) {
  const [expanded, setExpanded] = useState(isExpanded);
  const [activeSection, setActiveSection] = useState<string | null>(null);

  const handleToggle = () => {
    const newState = !expanded;
    setExpanded(newState);
    onToggle?.(newState);
  };

  const sections = [
    { id: "user-exits", title: "📘 USER EXITS", count: findings.userExits.length },
    { id: "apis", title: "📡 APIs", count: findings.apis.length },
    { id: "schemas", title: "🗄️  DATABASE SCHEMAS", count: findings.databaseSchemas.length },
    { id: "patterns", title: "🔄 PATTERNS", count: findings.patterns.length },
    { id: "config", title: "⚙️  CONFIGURATION", count: findings.configurationItems.length },
    { id: "issues", title: "⚠️  KNOWN ISSUES", count: findings.corruptedDataScenarios.length },
  ];

  return (
    <div className="bg-slate-50 dark:bg-slate-800 rounded-lg border border-slate-200 dark:border-slate-700 p-4 mb-6">
      {/* Header */}
      <button
        onClick={handleToggle}
        className="w-full flex items-center justify-between font-semibold text-slate-900 dark:text-white hover:bg-slate-100 dark:hover:bg-slate-700 p-2 rounded transition-colors"
      >
        <span>📋 Research Findings</span>
        <span className="text-sm text-slate-600 dark:text-slate-400">
          {expanded ? "↓ Hide" : "→ Show"}
        </span>
      </button>

      {/* Content */}
      {expanded && (
        <div className="mt-4 space-y-3">
          {sections.map((section) => (
            <div
              key={section.id}
              className="border border-slate-200 dark:border-slate-600 rounded overflow-hidden"
            >
              <button
                onClick={() =>
                  setActiveSection(activeSection === section.id ? null : section.id)
                }
                className="w-full flex items-center justify-between p-3 hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors bg-white dark:bg-slate-900"
              >
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  {section.title}{" "}
                  <span className="text-xs text-slate-500">({section.count})</span>
                </span>
                <span className="text-slate-600 dark:text-slate-400">
                  {activeSection === section.id ? "▼" : "▶"}
                </span>
              </button>

              {activeSection === section.id && (
                <div className="border-t border-slate-200 dark:border-slate-600 p-3 bg-white dark:bg-slate-900 space-y-2">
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
  switch (sectionId) {
    case "user-exits":
      return findings.userExits.map((ue, idx) => (
        <div key={idx} className="text-sm p-2 bg-blue-50 dark:bg-blue-900/20 rounded">
          <p className="font-semibold text-blue-900 dark:text-blue-100">{ue.name}</p>
          <p className="text-slate-700 dark:text-slate-300 text-xs mt-1">{ue.purpose}</p>
          <p className="text-slate-600 dark:text-slate-400 text-xs mt-1">
            <span className="font-medium">Interface:</span> {ue.interface}
          </p>
          <p className="text-slate-600 dark:text-slate-400 text-xs mt-1">
            <span className="font-medium">Method:</span> {ue.keyMethod}
          </p>
          {ue.relatedApis.length > 0 && (
            <p className="text-slate-600 dark:text-slate-400 text-xs mt-1">
              <span className="font-medium">Related APIs:</span> {ue.relatedApis.join(", ")}
            </p>
          )}
          <p className="text-slate-500 dark:text-slate-500 text-xs mt-2 italic">
            📌 {ue.evidenceSource}
          </p>
        </div>
      ));

    case "apis":
      return findings.apis.map((api, idx) => (
        <div key={idx} className="text-sm p-2 bg-green-50 dark:bg-green-900/20 rounded">
          <p className="font-semibold text-green-900 dark:text-green-100">{api.name}</p>
          <p className="text-slate-600 dark:text-slate-400 text-xs mt-1 font-mono">
            {api.method}
          </p>
          {Object.keys(api.parameters).length > 0 && (
            <div className="mt-2">
              <p className="font-medium text-slate-700 dark:text-slate-300 text-xs">Parameters:</p>
              <ul className="list-disc list-inside text-slate-600 dark:text-slate-400 text-xs ml-1">
                {Object.entries(api.parameters).map(([key, desc], i) => (
                  <li key={i}>
                    <span className="font-mono text-xs">{key}</span> - {desc}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {api.supplyTypesConsidered && api.supplyTypesConsidered.length > 0 && (
            <p className="text-slate-600 dark:text-slate-400 text-xs mt-2">
              <span className="font-medium">Supply Types:</span> {api.supplyTypesConsidered.join(", ")}
            </p>
          )}
          <p className="text-slate-500 dark:text-slate-500 text-xs mt-2 italic">
            📌 {api.evidenceSource}
          </p>
        </div>
      ));

    case "schemas":
      return findings.databaseSchemas.map((schema, idx) => (
        <div key={idx} className="text-sm p-2 bg-purple-50 dark:bg-purple-900/20 rounded">
          <p className="font-semibold text-purple-900 dark:text-purple-100 font-mono">
            {schema.table}
          </p>
          <p className="text-slate-700 dark:text-slate-300 text-xs mt-1">{schema.purpose}</p>
          <div className="mt-2">
            <p className="font-medium text-slate-700 dark:text-slate-300 text-xs">Key Columns:</p>
            <ul className="list-disc list-inside text-slate-600 dark:text-slate-400 text-xs ml-1">
              {Object.entries(schema.keyColumns).map(([col, desc], i) => (
                <li key={i}>
                  <span className="font-mono text-xs">{col}</span> → {desc}
                </li>
              ))}
            </ul>
          </div>
          <p className="text-slate-500 dark:text-slate-500 text-xs mt-2 italic">
            📌 {schema.evidenceSource}
          </p>
        </div>
      ));

    case "patterns":
      return findings.patterns.map((pattern, idx) => (
        <div key={idx} className="text-sm p-2 bg-amber-50 dark:bg-amber-900/20 rounded">
          <p className="font-semibold text-amber-900 dark:text-amber-100">{pattern.patternName}</p>
          <p className="text-slate-700 dark:text-slate-300 text-xs mt-1">{pattern.description}</p>
          <p className="text-slate-600 dark:text-slate-400 text-xs mt-1">
            <span className="font-medium">When used:</span> {pattern.whenUsed}
          </p>
          {pattern.risk && (
            <p className="text-red-600 dark:text-red-400 text-xs mt-1 font-medium">
              ⚠️ Risk: {pattern.risk}
            </p>
          )}
          {pattern.pros && (
            <p className="text-green-600 dark:text-green-400 text-xs mt-1">
              ✓ Pros: {pattern.pros.join(", ")}
            </p>
          )}
          {pattern.cons && (
            <p className="text-red-600 dark:text-red-400 text-xs mt-1">
              ✗ Cons: {pattern.cons.join(", ")}
            </p>
          )}
          <p className="text-slate-500 dark:text-slate-500 text-xs mt-2 italic">
            📌 {pattern.evidenceSource}
          </p>
        </div>
      ));

    case "config":
      return findings.configurationItems.map((config, idx) => (
        <div key={idx} className="text-sm p-2 bg-indigo-50 dark:bg-indigo-900/20 rounded">
          <p className="font-semibold text-indigo-900 dark:text-indigo-100">{config.name}</p>
          <p className="text-slate-600 dark:text-slate-400 text-xs mt-1">
            📍 {config.location}
          </p>
          <p className="text-slate-700 dark:text-slate-300 text-xs mt-1">{config.whatToConfigure}</p>
          {config.mustInclude && (
            <p className="text-slate-600 dark:text-slate-400 text-xs mt-1 font-medium">
              ✓ Must include: {config.mustInclude}
            </p>
          )}
          <p className="text-slate-500 dark:text-slate-500 text-xs mt-2 italic">
            📌 {config.evidenceSource}
          </p>
        </div>
      ));

    case "issues":
      return findings.corruptedDataScenarios.map((issue, idx) => (
        <div key={idx} className="text-sm p-2 bg-red-50 dark:bg-red-900/20 rounded">
          <p className="font-semibold text-red-900 dark:text-red-100">{issue.scenario}</p>
          <p className="text-slate-700 dark:text-slate-300 text-xs mt-1">
            <span className="font-medium">Symptom:</span> {issue.symptom}
          </p>
          <div className="mt-2">
            <p className="font-medium text-slate-700 dark:text-slate-300 text-xs">
              Mitigation options:
            </p>
            <ul className="list-disc list-inside text-slate-600 dark:text-slate-400 text-xs ml-1">
              {issue.mitigationOptions.map((option, i) => (
                <li key={i}>{option}</li>
              ))}
            </ul>
          </div>
        </div>
      ));

    default:
      return null;
  }
}
