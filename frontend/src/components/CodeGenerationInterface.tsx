"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { useCodeGenerationStore } from "@/store/code-generation-store";
import { streamChat } from "@/lib/chat-streaming";
import ClarificationQuestion from "./ClarificationQuestion";
import ApprovalModal from "./ApprovalModal";
import CodeBlockDisplay from "./CodeBlockDisplay";

export default function CodeGenerationInterface() {
  const [mounted, setMounted] = useState(false);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [pendingApproval, setPendingApproval] = useState<{
    code: string;
    filePath?: string;
    className?: string;
    approvalRequestId: string;
    files?: Array<{ code: string; className: string; packageName?: string }>;
  } | null>(null);

  const store = useCodeGenerationStore();
  const { session, messages, initializeSession, addMessage, setPhase, setPendingQuestions, addClarification } = store;

  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const extractQuestionsFromResponse = (text: string): string[] => {
    // Extract clarifying questions: **Q#: question text?**
    // Handle both single-line and multi-line questions
    const questions: string[] = [];

    // Pattern: **Q#: ... up to next **Q or end of string
    // This handles multi-line questions better
    const qPattern = /\*\*Q\d+:\s*([\s\S]*?)(?=\*\*Q\d+:|$)/g;
    let match;

    while ((match = qPattern.exec(text)) !== null) {
      if (match[1]) {
        let q = match[1].trim();

        // Remove trailing ** if present
        q = q.replace(/\*\*$/, "").trim();

        // Remove trailing question mark for validation, add back later
        const hasQuestionMark = q.endsWith("?");
        q = q.replace(/\?+$/, "").trim();

        // Skip if it looks like an option list item (starts with dash)
        // Skip if too short or already included
        if (!q.startsWith("-") && q.length > 10 && !questions.includes(q)) {
          questions.push(q + (hasQuestionMark ? "?" : "?"));
        }
      }
    }

    return questions.slice(0, 5); // Limit to 5 questions
  };

  const extractCodeFromResponse = (text: string): { code: string; className: string } | null => {
    const codeMatch = text.match(/```java\n([\s\S]*?)\n```/);
    if (!codeMatch) return null;

    const code = codeMatch[1];
    const classNameMatch = code.match(/class\s+(\w+)/);
    const className = classNameMatch ? classNameMatch[1] : "GeneratedClass";

    return { code, className };
  };

  const extractAllCodeBlocksFromResponse = (text: string): Array<{ code: string; className: string; packageName?: string }> => {
    const codeBlockRegex = /```java\n([\s\S]*?)\n```/g;
    const matches = [];
    let match;

    while ((match = codeBlockRegex.exec(text)) !== null) {
      const code = match[1];
      const classNameMatch = code.match(/class\s+(\w+)/);
      const className = classNameMatch ? classNameMatch[1] : "GeneratedClass";

      const packageMatch = code.match(/package\s+([\w.]+);/);
      const packageName = packageMatch ? packageMatch[1] : undefined;

      // Warn if no package declaration found
      if (!packageName) {
        console.warn("[Code Gen] ⚠️ Warning: Generated code missing package declaration. File will be written to root of src/ directory.");
      }

      matches.push({ code, className, packageName });
    }

    return matches;
  };

  const handleSubmit = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      if (!input.trim() || isStreaming) return;

      const userInput = input;
      setInput("");
      setIsStreaming(true);

      try {
        if (!session) {
          // Initialize session first (get session_id before making requests)
          initializeSession(userInput);
          // Session will be available after initialization, use a generated one for this request
          const sessionId = `session-${Date.now()}`;

          let fullResponse = "";

          // Use the code-generation endpoint with explicit phase
          await streamChat(
            [{ role: "user" as const, content: userInput }],
            {
              endpoint: "/api/code-generation",  // Use code-gen endpoint
              phase: "research" as const,  // Explicit phase
              session_id: sessionId,
              onText: (delta: string) => {
                fullResponse += delta;
              },
              onToolStart: (toolName: string) => {
                console.log(`[Tool] Starting: ${toolName}`);
              },
              onToolEnd: (toolCallId: string, output: string) => {
                console.log(`[Tool] Completed: ${toolCallId}`);
              },
              onError: (error: string) => {
                console.error("[Stream Error]", error);
                addMessage("assistant", `Error: ${error}`);
              },
            }
          );

          // Show research findings with source citations
          console.log("[Code Gen] Response received, length:", fullResponse.length);

          // Extract RESEARCH EVIDENCE section (contains actual tool results)
          const evidenceMatch = fullResponse.match(/## RESEARCH EVIDENCE\n\n([\s\S]*?)(?=\n\n|$)/);
          const evidenceSection = evidenceMatch ? evidenceMatch[1] : "";

          // Extract tool names from evidence
          const sourceMatches = evidenceSection.match(/\[Source: (\w+)\]/g) || [];
          const uniqueSources = [...new Set(sourceMatches)].map(s => s.replace(/[\[\]Source: ]/g, ""));

          // Get text portion (before RESEARCH EVIDENCE)
          const textPortion = fullResponse.split("## RESEARCH EVIDENCE")[0].trim();

          // Display research summary
          const researchDisplay = `📚 **Research Complete**\n\nEvidence gathered from: ${uniqueSources.length > 0 ? uniqueSources.join(", ") : "Sterling tools and knowledge base"}\n\n**Research Summary:**\n${textPortion}`;
          addMessage("assistant", researchDisplay);
          addMessage("assistant", "✅ Research findings grounded in evidence. Now let me ask clarifying questions based on these findings...");

          // Automatically trigger clarification phase (per architectural plan)
          setPhase("clarification");

          let clarificationResponse = "";

          await streamChat(
            [
              { role: "user" as const, content: userInput }
            ],
            {
              endpoint: "/api/code-generation",
              phase: "clarification" as const,
              session_id: sessionId,
              research_context: { findings: fullResponse },
              onText: (delta: string) => {
                clarificationResponse += delta;
              },
              onError: (error: string) => {
                console.error("[Clarification Error]", error);
                addMessage("assistant", `Error: ${error}`);
              },
            }
          );

          // Extract questions from clarification response
          const questions = extractQuestionsFromResponse(clarificationResponse);
          console.log("[Code Gen] Questions extracted:", questions);

          if (questions.length > 0) {
            // Show evidence chain: Research → Questions (grounded in research)
            addMessage("assistant", "🔗 **Evidence Chain**\n- ✅ Research: Gathered APIs, schemas, patterns\n- 🔄 Clarification: Asking questions grounded in research findings\n- ⏳ Next: Generation will use research + your answers\n\n📋 Here are my clarifying questions (each grounded in research):");
            setPendingQuestions(questions);
          } else {
            // If extraction failed, show full response as fallback
            console.log("[Code Gen] No questions found");
            addMessage("assistant", clarificationResponse);
          }
        } else {
          // Follow-up message after code generation
          addMessage("user", userInput);

          let fullResponse = "";

          await streamChat(
            [
              ...messages.map((m) => ({
                role: m.role as "user" | "assistant",
                content: m.content,
              })),
              { role: "user" as const, content: userInput },
            ],
            {
              onText: (delta: string) => {
                fullResponse += delta;
              },
              onError: (error: string) => {
                console.error("[Follow-up Error]", error);
                addMessage("assistant", `Error: ${error}`);
              },
            }
          );

          // Check if this response contains code
          const allCodeBlocks = extractAllCodeBlocksFromResponse(fullResponse);
          if (allCodeBlocks.length > 0) {
            // Extract text explanation (everything before the first code block)
            const codeBlockIndex = fullResponse.indexOf("```java");
            const explanation = codeBlockIndex > 0 ? fullResponse.substring(0, codeBlockIndex).trim() : "";

            // Add explanation as text message (if any)
            if (explanation.length > 0) {
              addMessage("assistant", explanation);
            }

            // Add each code block as separate message
            for (const codeBlock of allCodeBlocks) {
              addMessage("assistant", `\`\`\`java\n${codeBlock.code}\n\`\`\``);
            }

            // Show approval modal for all files
            setPendingApproval({
              code: allCodeBlocks.map(b => b.code).join("\n\n---\n\n"), // For display
              files: allCodeBlocks.map((block) => ({
                code: block.code,
                className: block.className,
                packageName: block.packageName,
              })),
              filePath: "", // Not used for multiple files
              className: "", // Not used for multiple files
              approvalRequestId: `req-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
            });
          } else {
            // No code in response, add as regular message
            addMessage("assistant", fullResponse);
          }
        }
      } catch (error) {
        console.error("[Submit Error]", error);
        addMessage("assistant", `Error: ${(error as Error).message}`);
      } finally {
        setIsStreaming(false);
      }
    },
    [input, session, messages, initializeSession, addMessage, setPhase, setPendingQuestions, store]
  );

  const handleClarificationAnswer = useCallback(
    async (answer: string) => {
      if (!session || session.phase !== "clarification") return;

      const currentQuestion = session.pending_questions[session.current_question_index];

      // Use addClarification which tracks the answer AND increments the index
      addClarification(currentQuestion, answer);

      const allQuestionsAnswered = (session.current_question_index + 1) >= session.pending_questions.length;

      if (allQuestionsAnswered) {
        // All questions answered - trigger code generation
        setIsStreaming(true);
        addMessage("assistant", "⏳ Generating Java code...");

        // Use all messages - backend now only stores text responses, not tool blocks
        const leanMessages: Array<{ role: "user" | "assistant"; content: string }> = [];
        for (const msg of messages) {
          leanMessages.push({
            role: msg.role as "user" | "assistant",
            content: msg.content,
          });
        }

        try {
          let fullResponse = "";

          // Call code generation with lean history and explicit phase
          await streamChat(
            [
              ...leanMessages,
              { role: "user" as const, content: "Based on my answers above, please generate the complete Java code implementation now." },
            ],
            {
              endpoint: "/api/code-generation",
              phase: "generation",  // Explicit phase for code generation
              session_id: session.session_id,
              research_context: { findings: session.research_context },
              clarifications: session.clarifications,
              onText: (delta: string) => {
                fullResponse += delta;
              },
              onError: (error: string) => {
                console.error("[Code Gen Stream Error]", error);
                addMessage("assistant", `Error: ${error}`);
              },
            }
          );

          // Extract code from response
          const codeExtraction = extractCodeFromResponse(fullResponse);
          if (codeExtraction) {
            const { code, className } = codeExtraction;

            // Show complete evidence chain
            addMessage("assistant", "✅ **Code Generation Complete**\n\n🔗 **Evidence Chain Summary**:\n- 📚 Research: Retrieved APIs, schemas, patterns\n- ❓ Clarification: Asked questions grounded in research\n- ✅ Your Answers: Specified design decisions\n- 💻 Generated Code: Uses APIs/patterns from research + your preferences\n\nThe code above uses Sterling framework components discovered in research and follows the patterns you specified.");
            addMessage("assistant", `\`\`\`java\n${code}\n\`\`\``);

            // Show approval modal
            setPendingApproval({
              code,
              filePath: `src/com/yantra/yfs/ext/${className}.java`,
              className,
              approvalRequestId: `req-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
            });

            setPhase("generated_code");
          } else {
            addMessage("assistant", "⚠️ Code generation completed but no code was returned. Please try again.");
          }
        } catch (error) {
          console.error("[Code Gen Error]", error);
          addMessage("assistant", `Error: ${(error as Error).message}`);
        } finally {
          setIsStreaming(false);
        }
      }
    },
    [session, messages, addMessage, setPhase, store]
  );

  const handleApproveCode = async () => {
    if (!pendingApproval) return;

    setIsStreaming(true);

    try {
      console.log("[Approval] Approving code generation:", pendingApproval.approvalRequestId);

      // Handle multiple files or single file
      const files = pendingApproval.files || [
        {
          code: pendingApproval.code,
          className: pendingApproval.className || "GeneratedClass",
          packageName: undefined,
        },
      ];

      const res = await fetch("/api/code-approval", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          approval_request_id: pendingApproval.approvalRequestId,
          files: files,
        }),
      });

      if (!res.ok) {
        // e.g. 403 when the user's role may not approve code
        const failure = await res.json().catch(() => ({}));
        throw new Error(failure.error ?? `HTTP ${res.status}`);
      }

      const data = await res.json();
      console.log("[Approval] Success:", data);

      // Build message showing all written files
      const filesWritten = data.files_written
        ? data.files_written
            .map((f: { file_path: string }) => `• ${f.file_path}`)
            .join("\n")
        : data.file_path;

      addMessage(
        "assistant",
        `✅ Code approved and written to:\n${filesWritten}\n\nYou can ask follow-up questions, request modifications, or start a new code generation.`
      );
    } catch (error) {
      console.error("[Approval] Error:", error);
      addMessage("assistant", `❌ Approval failed: ${(error as Error).message}`);
    } finally {
      setPendingApproval(null);
      setIsStreaming(false);
    }
  };

  const handleDenyCode = () => {
    console.log("[Approval] Code denied");
    addMessage(
      "assistant",
      "Code denied. You can request modifications, ask follow-up questions, or start a new code generation request."
    );
    setPendingApproval(null);
  };

  const showClarification =
    session &&
    session.phase === "clarification" &&
    session.current_question_index < session.pending_questions.length;

  if (!mounted) return null;

  return (
    <div className="w-full h-full flex flex-col overflow-hidden bg-white dark:bg-slate-950 transition-colors">
      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-4xl mx-auto px-6 py-6 space-y-4">
          {messages.map((msg) => {
            const isJavaCode =
              msg.content.includes("package ") ||
              msg.content.includes("public class") ||
              msg.content.includes("import ");

            return (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {isJavaCode && msg.role === "assistant" ? (
                  <div className="w-full max-w-2xl">
                    <CodeBlockDisplay
                      code={msg.content}
                      language="java"
                      fileName="GeneratedCode.java"
                    />
                  </div>
                ) : (
                  <div
                    className={`max-w-lg px-4 py-2 rounded-lg text-sm ${
                      msg.role === "user"
                        ? "bg-purple-600 text-white rounded-br-none"
                        : "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100 rounded-bl-none"
                    }`}
                  >
                    {msg.content}
                  </div>
                )}
              </div>
            );
          })}
          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input Area */}
      <div className="border-t border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-6">
        <div className="max-w-4xl mx-auto space-y-3">
          {showClarification ? (
            <ClarificationQuestion
              question={session!.pending_questions[session!.current_question_index]}
              questionIndex={session!.current_question_index}
              totalQuestions={session!.pending_questions.length}
              onAnswer={handleClarificationAnswer}
              isLoading={isStreaming}
            />
          ) : (
            <form onSubmit={handleSubmit} className="flex gap-3">
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Describe the Java code you want to generate..."
                disabled={isStreaming}
                className="flex-1 px-3 py-2 border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 rounded text-sm placeholder-slate-500 dark:placeholder-slate-400 focus:outline-none focus:border-purple-500 focus:ring-1 focus:ring-purple-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              />
              <button
                type="submit"
                disabled={!input.trim() || isStreaming}
                className="px-3 py-1.5 bg-purple-600 hover:bg-purple-700 text-white rounded font-medium text-xs disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {isStreaming ? "..." : "Send"}
              </button>
            </form>
          )}

          {session && (
            <div className="flex justify-end">
              <button
                onClick={() => {
                  store.clear();
                  setInput("");
                }}
                className="px-2 py-1 text-xs font-medium text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 transition-colors"
              >
                Clear
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Approval Modal */}
      {pendingApproval && (
        <ApprovalModal
          code={pendingApproval.code}
          filePath={pendingApproval.filePath ?? ""}
          className={pendingApproval.className ?? ""}
          approvalRequestId={pendingApproval.approvalRequestId}
          onApprove={handleApproveCode}
          onDeny={handleDenyCode}
        />
      )}
    </div>
  );
}
