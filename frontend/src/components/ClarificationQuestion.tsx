"use client";

import React, { useState, useEffect } from "react";

interface ClarificationQuestionProps {
  question: string;
  questionIndex: number;
  totalQuestions: number;
  onAnswer: (answer: string) => void;
  isLoading?: boolean;
}

export default function ClarificationQuestion({
  question,
  questionIndex,
  totalQuestions,
  onAnswer,
  isLoading = false,
}: ClarificationQuestionProps) {
  const [answer, setAnswer] = useState("");
  const inputRef = React.useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (answer.trim()) {
      onAnswer(answer);
      setAnswer("");
    }
  };

  return (
    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg p-6 space-y-4">
      {/* Header with progress */}
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider">
          Question {questionIndex + 1} of {totalQuestions}
        </span>
        <div className="flex gap-1">
          {Array.from({ length: totalQuestions }).map((_, i) => (
            <div
              key={i}
              className={`h-2 rounded-full transition-colors ${
                i < questionIndex
                  ? "bg-green-600"
                  : i === questionIndex
                    ? "bg-purple-600"
                    : "bg-slate-200 dark:bg-slate-700"
              }`}
              style={{ width: `${100 / totalQuestions}%` }}
            />
          ))}
        </div>
      </div>

      {/* Question */}
      <p className="text-base font-semibold text-slate-900 dark:text-white leading-relaxed">
        {question}
      </p>

      {/* Answer input form */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          ref={inputRef}
          type="text"
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          placeholder="Type your answer..."
          disabled={isLoading}
          className="flex-1 px-3 py-2 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-600 rounded-lg text-sm text-slate-900 dark:text-white placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none focus:border-purple-500 focus:ring-1 focus:ring-purple-500 disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={!answer.trim() || isLoading}
          className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-lg font-semibold text-sm disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {isLoading ? "..." : questionIndex === totalQuestions - 1 ? "Generate Code" : "Next →"}
        </button>
      </form>
    </div>
  );
}
