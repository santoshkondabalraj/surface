import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface Clarification {
  question: string;
  answer: string;
  index: number;
}

export interface CodeGenerationSession {
  session_id: string;
  user_story: string;
  phase: "input" | "research" | "clarification" | "generated_code" | "pending_approval";
  research_context: string;
  clarifications: Clarification[];
  current_question_index: number;
  pending_questions: string[];
  generated_code?: string;
  file_path?: string;
  approval_request_id?: string;
  checkpoint_id?: string;
  created_at: number;
}

interface CodeGenerationStore {
  session: CodeGenerationSession | null;
  messages: Array<{
    id: string;
    role: "user" | "assistant";
    content: string;
    timestamp: number;
  }>;

  // Actions
  initializeSession: (user_story: string) => void;
  addMessage: (role: "user" | "assistant", content: string) => void;
  setPhase: (phase: CodeGenerationSession["phase"]) => void;
  setResearchContext: (context: string, checkpoint_id?: string) => void;
  addClarification: (question: string, answer: string) => void;
  setPendingQuestions: (questions: string[]) => void;
  setGeneratedCode: (
    code: string,
    file_path: string,
    approval_request_id: string,
    checkpoint_id: string
  ) => void;
  clear: () => void;
}

export const useCodeGenerationStore = create<CodeGenerationStore>()(
  persist(
    (set, get) => ({
      session: null,
      messages: [],

      initializeSession: (user_story) =>
        set((state) => {
          const session_id = `session-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
          const timestamp = Date.now();
          return {
            session: {
              session_id,
              user_story,
              phase: "research",
              research_context: "",
              clarifications: [],
              current_question_index: 0,
              pending_questions: [],
              created_at: timestamp,
            },
            messages: [
              {
                id: `${session_id}-msg-0`,
                role: "user",
                content: user_story,
                timestamp,
              },
            ],
          };
        }),

      addMessage: (role, content) =>
        set((state) => {
          const nextIndex = state.messages.length;
          const session_id = state.session?.session_id || "default";
          return {
            messages: [
              ...state.messages,
              {
                id: `${session_id}-msg-${nextIndex}`,
                role,
                content,
                timestamp: Date.now(),
              },
            ],
          };
        }),

      setPhase: (phase) =>
        set((state) => {
          if (!state.session) return state;
          return {
            session: { ...state.session, phase },
          };
        }),

      setResearchContext: (context, checkpoint_id) =>
        set((state) => {
          if (!state.session) return state;
          return {
            session: {
              ...state.session,
              research_context: context,
              phase: "clarification",
              checkpoint_id,
            },
          };
        }),

      addClarification: (question, answer) =>
        set((state) => {
          if (!state.session) return state;
          const newClarifications = [
            ...state.session.clarifications,
            {
              question,
              answer,
              index: state.session.clarifications.length,
            },
          ];
          const session_id = state.session.session_id;
          const nextIndex = state.messages.length;

          // Extract question text if it's an enhanced question object
          const questionText = typeof question === "string"
            ? question
            : (question as any).question || JSON.stringify(question);

          return {
            session: {
              ...state.session,
              clarifications: newClarifications,
              current_question_index: state.session.current_question_index + 1,
            },
            messages: [
              ...state.messages,
              {
                id: `${session_id}-msg-${nextIndex}`,
                role: "assistant",
                content: `Q: ${questionText}`,
                timestamp: Date.now(),
              },
              {
                id: `${session_id}-msg-${nextIndex + 1}`,
                role: "user",
                content: answer,
                timestamp: Date.now(),
              },
            ],
          };
        }),

      setPendingQuestions: (questions) =>
        set((state) => {
          if (!state.session) return state;
          return {
            session: {
              ...state.session,
              pending_questions: questions,
              current_question_index: 0,
            },
          };
        }),

      setGeneratedCode: (code, file_path, approval_request_id, checkpoint_id) =>
        set((state) => {
          if (!state.session) return state;
          const session_id = state.session.session_id;
          const nextIndex = state.messages.length;
          return {
            session: {
              ...state.session,
              generated_code: code,
              file_path,
              approval_request_id,
              checkpoint_id,
              phase: "pending_approval",
            },
            messages: [
              ...state.messages,
              {
                id: `${session_id}-msg-${nextIndex}`,
                role: "assistant",
                content: `\`\`\`java\n${code}\n\`\`\``,
                timestamp: Date.now(),
              },
            ],
          };
        }),

      clear: () => set({ session: null, messages: [] }),
    }),
    {
      name: "code-generation-store",
    }
  )
);
