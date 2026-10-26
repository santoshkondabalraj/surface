"use client";

import { useState, useRef, useEffect } from "react";
import { streamChat } from "@/lib/chat-streaming";
import { useBufferedStreaming } from "@/lib/useBufferedStreaming";
import { useQueryHistory } from "@/hooks/useQueryHistory";
import MessageRenderer from "./MessageRenderer";
import QueryHistoryPanel from "./QueryHistoryPanel";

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
  query: string;
}

export interface InventoryScreen {
  // Agent service screen id; also the Keycloak permission screen:<id>
  id: string;
  inputLabel: string;
  placeholder: string;
  cards: QuestionCard[];
}

// Inventory chat screens, keyed by sidebar section id
export const INVENTORY_SCREENS: Record<string, InventoryScreen> = {
  "inventory-explorer": {
    id: "inventory_explorer",
    inputLabel: "Ask about inventory",
    placeholder: "Ask about inventory APIs, tables, user exits, events, how-to...",
    cards: [
      { label: "Find an API", emoji: "🔎", description: "Which API answers my question", query: "Which API should I use to check available inventory (ATP) for an item?" },
      { label: "Table Columns", emoji: "🗂️", description: "Columns of an inventory table", query: "What columns are in the YFS_INVENTORY_SUPPLY table?" },
      { label: "User Exits", emoji: "🧩", description: "User exits called by an API", query: "What user exits are called by reserveItemInventory?" },
      { label: "Events", emoji: "📣", description: "Events published by an API", query: "What events are published when inventory is adjusted with adjustInventory?" },
    ],
  },
  availability: {
    id: "stock_availability",
    inputLabel: "Availability Search",
    placeholder: "Ask about stock levels, availability across locations, supply chain status...",
    cards: [
      { label: "SKU-Location", emoji: "📍", description: "Check availability at specific location", query: "What is the available stock for SKU [e.g., SKU-EL-4521] at location [e.g., Hub-Central]?" },
      { label: "SKU-Enterprise", emoji: "🏢", description: "Total availability across enterprise", query: "What is the total available stock for SKU [e.g., SKU-EL-4521] across enterprise [e.g., North America]?" },
      { label: "SKU-Cluster", emoji: "🔗", description: "Availability across cluster", query: "What is the available stock for SKU [e.g., SKU-EL-4521] across cluster [e.g., Metro-East]?" },
      { label: "Supply vs Demand", emoji: "📊", description: "Supply and demand for an item", query: "Show the supply and demand quantities for SKU [e.g., SKU-EL-4521] across all nodes." },
    ],
  },
  "inventory-errors": {
    id: "inventory_errors",
    inputLabel: "Investigate an inventory error",
    placeholder: "Ask why an inventory update, adjustment or reservation failed...",
    cards: [
      { label: "Recent Errors", emoji: "🧯", description: "Latest inventory-related reprocess errors", query: "Show the last 10 reprocess errors related to inventory." },
      { label: "Failed Reservation", emoji: "🔒", description: "Why a reservation failed", query: "Why did the inventory reservation for item [e.g., ITEM001] fail?" },
      { label: "Failed Adjustment", emoji: "⚖️", description: "Why an adjustment failed", query: "Why did the inventory adjustment for item [e.g., ITEM001] at node [e.g., NODE1] fail?" },
      { label: "Error Code", emoji: "🏷️", description: "What an error code means", query: "What does inventory error code [e.g., YFS10003] mean and how do I fix it?" },
    ],
  },
};

export default function InventoryChatPanel({ screen }: { screen: InventoryScreen }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputValue, setInputValue] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const { history, addQuery, clearHistory } = useQueryHistory({
    storageKey: `${screen.id}-history`,
    maxItems: 10,
  });

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleCardClick = (card: QuestionCard) => {
    setInputValue(card.query);
    inputRef.current?.focus();
  };

  const currentAssistantIdRef = useRef<string>("");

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

  const handleSendMessage = async () => {
    if (!inputValue.trim()) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: inputValue,
      timestamp: new Date(),
    };

    addQuery(inputValue);

    setInputValue("");
    setIsLoading(true);

    // Create assistant message placeholder with unique ID
    const assistantId = (Date.now() + Math.random()).toString();
    currentAssistantIdRef.current = assistantId;

    const assistantMessage: Message = {
      id: assistantId,
      role: "assistant",
      content: "",
      timestamp: new Date(),
    };

    // Update state FIRST (synchronously)
    const prevMessages = messages;
    setMessages([...messages, userMessage, assistantMessage]);

    // Then stream SEPARATELY (no async inside state setter)
    try {
      await streamChat(
        prevMessages.map((m) => ({ role: m.role, content: m.content })).concat([
          { role: "user", content: userMessage.content },
        ]),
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
                assistantMsg.content = `Error: ${error}`;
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

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  return (
    <div className="flex-1 flex flex-col overflow-hidden bg-white dark:bg-slate-950 transition-colors">
      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 overflow-y-auto w-full p-8 space-y-8">
        {/* Introduction */}
        <div className="text-sm text-slate-600 dark:text-slate-400 space-y-1">
          <p>• <span className="font-semibold">Question Cards:</span> Click any card below to populate a ready-to-use question</p>
          <p>• <span className="font-semibold">Free-form Search:</span> Use the text box to ask your own question</p>
        </div>

        {/* Question Cards */}
        <div className="grid grid-cols-2 gap-3">
          {screen.cards.map((card) => (
            <button
              key={card.label}
              onClick={() => handleCardClick(card)}
              className="border-2 border-slate-200 dark:border-slate-700 rounded-lg p-3 bg-gradient-to-br from-slate-50/50 to-slate-100/30 dark:from-slate-900/50 dark:to-slate-800/30 hover:border-purple-300 dark:hover:border-purple-600 transition-all text-left"
            >
              <div className="flex items-start gap-2">
                <span className="text-lg flex-shrink-0">{card.emoji}</span>
                <div className="min-w-0">
                  <p className="font-semibold text-slate-900 dark:text-white text-sm">{card.label}</p>
                  <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5 line-clamp-2">{card.description}</p>
                </div>
              </div>
            </button>
          ))}
        </div>

        {/* Messages Area */}
        {messages.length > 0 && (
          <div>
            <h3 className="text-lg font-bold text-slate-900 dark:text-white mb-6">
              Query Results
            </h3>
            <div className="space-y-4">
              {messages.map((message) => (
                <div
                  key={message.id}
                  className="border-2 border-slate-200 dark:border-slate-700 rounded-xl p-5 bg-gradient-to-br from-slate-50/50 to-slate-100/30 dark:from-slate-900/50 dark:to-slate-800/30"
                >
                  {message.role === "user" && (
                    <div className="mb-3 pb-3 border-b border-slate-200 dark:border-slate-700">
                      <p className="text-xs font-semibold text-slate-600 dark:text-slate-400">Your Query:</p>
                      <p className="text-sm text-slate-900 dark:text-white mt-1">{message.content}</p>
                    </div>
                  )}

                  {message.role === "assistant" && (
                    <div className="w-full" style={{ minHeight: '1.5em' }}>
                      <MessageRenderer
                        content={message.content}
                        isStreaming={isLoading && message === messages[messages.length - 1]}
                      />
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-3">
                        {message.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </p>
                    </div>
                  )}
                </div>
              ))}

              {isLoading && (
                <div className="border-2 border-slate-200 dark:border-slate-700 rounded-xl p-5 bg-gradient-to-br from-slate-50/50 to-slate-100/30 dark:from-slate-900/50 dark:to-slate-800/30 flex items-center gap-3">
                  <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce"></div>
                  <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: "0.2s" }}></div>
                  <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: "0.4s" }}></div>
                  <p className="text-sm text-slate-600 dark:text-slate-400">Processing query...</p>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          </div>
        )}

      </div>

      {/* Input Area */}
      <div className="border-t border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-8 transition-colors">
        <div className="max-w-4xl mx-auto">
          <p className="text-xs font-semibold text-slate-600 dark:text-slate-400 mb-2">
            {screen.inputLabel}
          </p>
          <div className="flex gap-2 items-end">
            <div className="flex-1 relative">
              <textarea
                ref={inputRef}
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={screen.placeholder}
                className="w-full bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg outline-none resize-none text-sm text-slate-900 dark:text-white placeholder-slate-400 dark:placeholder-slate-500 p-3 transition-colors"
                rows={2}
              />
              {inputValue.includes("[e.g.,") && (
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5 ml-1">
                  💡 Replace the bracketed placeholders with your own values
                </p>
              )}
            </div>
            <button
              onClick={handleSendMessage}
              disabled={!inputValue.trim() || isLoading}
              className={`flex-shrink-0 p-2.5 rounded-lg transition-colors ${
                inputValue.trim() && !isLoading
                  ? "text-purple-600 dark:text-purple-400 hover:opacity-80"
                  : "text-slate-400 dark:text-slate-600 opacity-50"
              }`}
              title="Send message (Enter)"
            >
              <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                <path d="M10.894 2.553a1 1 0 00-1.788 0l-7 14a1 1 0 001.169 1.409l5.951-1.488 5.951 1.488a1 1 0 001.169-1.409l-7-14z" />
              </svg>
            </button>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-500 text-center mt-2">⏎ Enter to send • Shift+⏎ New line</p>
        </div>

        {/* Query History Panel */}
        <QueryHistoryPanel
          history={history}
          onSelectQuery={(query) => setInputValue(query)}
          onClearHistory={clearHistory}
        />
        </div>
      </div>
    </div>
  );
}
