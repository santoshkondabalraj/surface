import { useState, useCallback } from "react";

interface Clarification {
  question: string;
  answer: string;
}

interface ClarificationFlowState {
  phase: "asking" | "collecting" | "complete";
  currentQuestionIndex: number;
  questions: string[];
  clarifications: Clarification[];
}

export function useClarificationFlow(initialQuestions: string[]) {
  const [state, setState] = useState<ClarificationFlowState>({
    phase: "asking",
    currentQuestionIndex: 0,
    questions: initialQuestions,
    clarifications: [],
  });

  const currentQuestion = state.questions[state.currentQuestionIndex];
  const hasMoreQuestions =
    state.currentQuestionIndex < state.questions.length - 1;
  const isComplete = state.currentQuestionIndex >= state.questions.length;

  const handleAnswer = useCallback(
    (answer: string) => {
      const newClarifications = [
        ...state.clarifications,
        {
          question: currentQuestion,
          answer,
        },
      ];

      if (hasMoreQuestions) {
        setState((prev) => ({
          ...prev,
          currentQuestionIndex: prev.currentQuestionIndex + 1,
          clarifications: newClarifications,
        }));
      } else {
        setState((prev) => ({
          ...prev,
          phase: "complete",
          clarifications: newClarifications,
        }));
      }
    },
    [state.clarifications, currentQuestion, hasMoreQuestions]
  );

  const skipToGeneration = useCallback(() => {
    setState((prev) => ({
      ...prev,
      phase: "complete",
    }));
  }, []);

  const reset = useCallback((newQuestions?: string[]) => {
    setState({
      phase: "asking",
      currentQuestionIndex: 0,
      questions: newQuestions || initialQuestions,
      clarifications: [],
    });
  }, [initialQuestions]);

  return {
    state,
    currentQuestion,
    hasMoreQuestions,
    isComplete,
    handleAnswer,
    skipToGeneration,
    reset,
  };
}
