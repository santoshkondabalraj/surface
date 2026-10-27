"use client";

import { useState, useRef, useEffect } from "react";
import { streamChat } from "@/lib/chat-streaming";
import { useBufferedStreaming } from "@/lib/useBufferedStreaming";
import { useQueryHistory } from "@/hooks/useQueryHistory";
import MessageRenderer from "./MessageRenderer";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
}

interface QuestionCard {
  label: string;
  emoji: string;
  description: string;
  // "[e.g., ...]" parts are placeholders the user fills in before sending
  query: string;
}

export interface InventoryScreen {
  // Agent service screen id; also the Keycloak permission screen:<id>
  id: string;
  welcome: string;
  placeholder: string;
  cards: QuestionCard[];
}

// Inventory chat screens, keyed by sidebar section id
export const INVENTORY_SCREENS: Record<string, InventoryScreen> = {
  "inventory-explorer": {
    id: "inventory_explorer",
    welcome: "Ask anything about Sterling inventory: APIs, tables, user exits, events and how-to.",
    placeholder: "Ask about inventory APIs, tables, user exits, events...",
    cards: [
      { label: "Find an API", emoji: "🔎", description: "Which API checks available inventory (ATP)?", query: "Which API should I use to check available inventory (ATP) for an item?" },
      { label: "Table columns", emoji: "🗂️", description: "Columns of YFS_INVENTORY_SUPPLY", query: "What columns are in the YFS_INVENTORY_SUPPLY table?" },
      { label: "User exits", emoji: "🧩", description: "User exits called by reserveItemInventory", query: "What user exits are called by reserveItemInventory?" },
      { label: "Events", emoji: "📣", description: "Events published by adjustInventory", query: "What events are published when inventory is adjusted with adjustInventory?" },
    ],
  },
  availability: {
    id: "stock_availability",
    welcome: "Check real stock, supply, demand and availability for an item at a node or across the network.",
    placeholder: "Ask about stock levels or availability for an item...",
    cards: [
      { label: "Item at a location", emoji: "📍", description: "Available stock at one node", query: "What is the available stock for SKU [e.g., SKU-EL-4521] at location [e.g., Hub-Central]?" },
      { label: "Item across enterprise", emoji: "🏢", description: "Total availability for an enterprise", query: "What is the total available stock for SKU [e.g., SKU-EL-4521] across enterprise [e.g., North America]?" },
      { label: "Item across cluster", emoji: "🔗", description: "Availability across a cluster", query: "What is the available stock for SKU [e.g., SKU-EL-4521] across cluster [e.g., Metro-East]?" },
      { label: "Supply vs demand", emoji: "📊", description: "Supply and demand for an item", query: "Show the supply and demand quantities for SKU [e.g., SKU-EL-4521] across all nodes." },
    ],
  },
  "inventory-errors": {
    id: "inventory_errors",
    welcome: "Find out why an inventory update, adjustment or reservation failed.",
    placeholder: "Describe the inventory error or ask about recent failures...",
    cards: [
      { label: "Recent errors", emoji: "🧯", description: "Latest inventory-related reprocess errors", query: "Show the last 10 reprocess errors related to inventory." },
      { label: "Failed reservation", emoji: "🔒", description: "Why a reservation failed", query: "Why did the inventory reservation for item [e.g., ITEM001] fail?" },
      { label: "Failed adjustment", emoji: "⚖️", description: "Why an adjustment failed", query: "Why did the inventory adjustment for item [e.g., ITEM001] at node [e.g., NODE1] fail?" },
      { label: "Error code", emoji: "🏷️", description: "What an error code means", query: "What does inventory error code [e.g., YFS10003] mean and how do I fix it?" },
    ],
  },
};

const hasPlaceholders = (text: string) => text.includes("[e.g.,");

export default function InventoryChatPanel({ screen }: { screen: InventoryScreen }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputValue, setInputValue] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const currentAssistantIdRef = useRef<string>("");

  const { history, addQuery } = useQueryHistory({
    storageKey: `${screen.id}-history`,
    maxItems: 10,
  });

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const { handleDelta, flushBuffer } = useBufferedStreaming((bufferedText: string) => {
    setMessages((current) => {
      const updated = [...current];
      const assistantMsg = updated.find((m) => m.id === currentAssistantIdRef.current);
      if (assistantMsg) {
        // Prevent duplicate appending if this updater is called multiple times
        if (!assistantMsg.content.endsWith(bufferedText)) {
          assistantMsg.content += bufferedText;
        }
      }
      return updated;
    });
  });

  const fillInput = (text: string) => {
    setInputValue(text);
    inputRef.current?.focus();
  };

  const sendMessage = async (text: string) => {
    const question = text.trim();
    if (!question || isLoading) return;

    const userMessage: Message = { id: Date.now().toString(), role: "user", content: question, timestamp: new Date() };
    const assistantId = (Date.now() + Math.random()).toString();
    currentAssistantIdRef.current = assistantId;
    const assistantMessage: Message = { id: assistantId, role: "assistant", content: "", timestamp: new Date() };

    addQuery(question);
    setInputValue("");
    setIsLoading(true);

    // Update state first, then stream separately (no async inside the state setter)
    const prevMessages = messages;
    setMessages([...messages, userMessage, assistantMessage]);

    try {
      await streamChat(
        prevMessages.map((m) => ({ role: m.role, content: m.content })).concat([{ role: "user", content: question }]),
        {
          // Agent service (via the frontend proxy) runs the LLM for this screen
          endpoint: `/api/agent/${screen.id}`,
          onText: handleDelta,
          onMessageStop: () => {
            flushBuffer();
            setIsLoading(false);
          },
          onError: (error: string) => {
            flushBuffer();
            setMessages((current) => {
              const updated = [...current];
              const assistantMsg = updated.find((m) => m.id === assistantId);
              if (assistantMsg) {
                assistantMsg.content = `⚠️ ${error}`;
              }
              return updated;
            });
            setIsLoading(false);
          },
        }
      );
    } catch {
      setIsLoading(false);
    }
  };

  // Ready-made questions are asked straight away; ones with placeholders are filled in first
  const handleCardClick = (card: QuestionCard) => {
    if (hasPlaceholders(card.query)) {
      fillInput(card.query);
    } else {
      sendMessage(card.query);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(inputValue);
    }
  };

  const startNewChat = () => {
    setMessages([]);
    setInputValue("");
    inputRef.current?.focus();
  };

  const recentQuestions = history.slice(0, 5);

  return (
    <div className="flex-1 flex flex-col overflow-hidden bg-white dark:bg-slate-950 transition-colors">
      {/* Conversation (or welcome) */}
      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center px-6 py-10">
            <div className="w-full max-w-3xl">
              <h2 className="text-xl font-semibold text-slate-900 dark:text-white text-center">How can I help?</h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 text-center mt-1 mb-8">{screen.welcome}</p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {screen.cards.map((card) => (
                  <button
                    key={card.label}
                    onClick={() => handleCardClick(card)}
                    className="group border border-slate-200 dark:border-slate-700 rounded-xl p-4 bg-white dark:bg-slate-900 hover:border-purple-300 dark:hover:border-purple-600 hover:shadow-sm transition-all text-left"
                  >
                    <div className="flex items-start gap-3">
                      <span className="text-xl flex-shrink-0">{card.emoji}</span>
                      <div className="min-w-0">
                        <p className="font-medium text-slate-900 dark:text-white text-sm">{card.label}</p>
                        <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{card.description}</p>
                      </div>
                    </div>
                  </button>
                ))}
              </div>

              {recentQuestions.length > 0 && (
                <div className="mt-8">
                  <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-2">Recent questions</p>
                  <div className="flex flex-wrap gap-2">
                    {recentQuestions.map((question) => (
                      <button
                        key={question}
                        onClick={() => fillInput(question)}
                        title={question}
                        className="max-w-full truncate text-xs text-slate-700 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded-full px-3 py-1.5 transition-colors"
                      >
                        {question}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto px-6 py-6 space-y-6">
            {messages.map((message) =>
              message.role === "user" ? (
                <div key={message.id} className="flex justify-end">
                  <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-purple-600 text-white px-4 py-2.5 text-sm whitespace-pre-wrap">
                    {message.content}
                  </div>
                </div>
              ) : (
                <div key={message.id} className="flex gap-3">
                  <div className="w-7 h-7 flex-shrink-0 rounded-full bg-gradient-to-br from-purple-600 to-purple-400 flex items-center justify-center text-white text-[10px] font-bold">
                    AI
                  </div>
                  <div className="flex-1 min-w-0">
                    {message.content ? (
                      <MessageRenderer
                        content={message.content}
                        isStreaming={isLoading && message === messages[messages.length - 1]}
                      />
                    ) : (
                      <div className="flex items-center gap-1.5 py-2" aria-label="Thinking">
                        <span className="w-2 h-2 bg-slate-400 rounded-full animate-bounce"></span>
                        <span className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: "0.2s" }}></span>
                        <span className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: "0.4s" }}></span>
                        <span className="text-xs text-slate-500 dark:text-slate-400 ml-1">Thinking…</span>
                      </div>
                    )}
                  </div>
                </div>
              )
            )}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Chat box, always at the bottom */}
      <div className="border-t border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-6 py-4">
        <div className="max-w-3xl mx-auto">
          <div className="flex items-end gap-2 rounded-2xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-3 py-2 focus-within:border-purple-400 dark:focus-within:border-purple-500 transition-colors">
            <textarea
              ref={inputRef}
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={screen.placeholder}
              rows={1}
              className="flex-1 max-h-40 resize-none bg-transparent outline-none text-sm text-slate-900 dark:text-white placeholder-slate-400 dark:placeholder-slate-500 py-1.5"
            />
            <button
              onClick={() => sendMessage(inputValue)}
              disabled={!inputValue.trim() || isLoading}
              title="Send (Enter)"
              className="flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center bg-purple-600 text-white disabled:bg-slate-200 disabled:text-slate-400 dark:disabled:bg-slate-700 transition-colors"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 12h14m-6-6 6 6-6 6" />
              </svg>
            </button>
          </div>
          <div className="flex items-center justify-between mt-2 text-xs text-slate-500 dark:text-slate-400">
            <span>
              {hasPlaceholders(inputValue)
                ? "💡 Replace the [e.g., …] parts with your own values"
                : "Enter to send · Shift+Enter for a new line"}
            </span>
            {messages.length > 0 && (
              <button
                onClick={startNewChat}
                disabled={isLoading}
                className="font-medium text-purple-700 dark:text-purple-400 hover:underline disabled:opacity-50"
              >
                + New chat
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
