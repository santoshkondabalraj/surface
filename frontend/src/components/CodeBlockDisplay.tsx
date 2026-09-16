"use client";

import { useState, useEffect } from "react";

interface CodeBlockDisplayProps {
  code: string;
  language?: string;
  fileName?: string;
}

export default function CodeBlockDisplay({
  code,
  language = "java",
  fileName,
}: CodeBlockDisplayProps) {
  const [html, setHtml] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Remove code block markers if present
  const cleanCode = code
    .replace(/^```[\w]*\n?/, "")
    .replace(/\n?```$/, "");

  useEffect(() => {
    let cancelled = false;
    import("shiki").then(({ codeToHtml }) => {
      codeToHtml(cleanCode, { lang: language || "text", theme: "github-light" })
        .then((result) => {
          if (!cancelled) setHtml(result);
        })
        .catch(() => {
          if (!cancelled) setHtml(null);
        });
    });
    return () => {
      cancelled = true;
    };
  }, [cleanCode, language]);

  const handleCopy = () => {
    navigator.clipboard.writeText(cleanCode).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <div className="relative group my-4 rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700">
      {/* File name header */}
      {fileName && (
        <div className="bg-slate-100 dark:bg-slate-800 px-4 py-2 border-b border-slate-200 dark:border-slate-700 text-xs font-mono text-slate-600 dark:text-slate-400">
          {fileName}
        </div>
      )}

      {/* Code block */}
      <div className="bg-white dark:bg-slate-950 overflow-x-auto">
        {html ? (
          <div dangerouslySetInnerHTML={{ __html: html }} className="text-sm" />
        ) : (
          <pre className="p-4 text-sm text-slate-700 dark:text-slate-300 font-mono leading-relaxed overflow-x-auto">
            <code>{cleanCode}</code>
          </pre>
        )}
      </div>

      {/* Toolbar */}
      <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity flex items-center gap-1 z-10">
        <button
          onClick={handleCopy}
          className="flex items-center gap-1 bg-slate-900 hover:bg-slate-800 dark:bg-slate-700 dark:hover:bg-slate-600 text-white px-2 py-1 rounded text-xs font-medium transition-colors"
        >
          {copied ? (
            <>
              <svg className="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
              </svg>
              Copied
            </>
          ) : (
            <>
              <svg className="w-3 h-3" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8">
                <path strokeLinecap="round" strokeLinejoin="round" d="M8 5H6a2 2 0 00-2 2v9a2 2 0 002 2h9a2 2 0 002-2v-2M8 5a2 2 0 002 2h2a2 2 0 002-2M8 5a2 2 0 012-2h2a2 2 0 012 2" />
              </svg>
              Copy
            </>
          )}
        </button>
      </div>
    </div>
  );
}
