"use client";

import { useState, useCallback, useEffect } from "react";
import type { Message } from "@/lib/types";

const VISIBLE_WINDOW = 10; // Keep 10 messages in DOM

export function useMessageVirtualization(messages: Message[]) {
  const [visibleRange, setVisibleRange] = useState({ start: 0, end: VISIBLE_WINDOW });
  const [isLoadingOlder, setIsLoadingOlder] = useState(false);

  // Always show latest messages
  useEffect(() => {
    const totalMessages = messages.length;
    const start = Math.max(0, totalMessages - VISIBLE_WINDOW);
    const end = totalMessages;
    setVisibleRange({ start, end });
  }, [messages.length]);

  const handleScroll = useCallback((e: React.UIEvent<HTMLDivElement>) => {
    const container = e.currentTarget;
    const isNearTop = container.scrollTop < 100;

    if (isNearTop && visibleRange.start > 0 && !isLoadingOlder) {
      setIsLoadingOlder(true);
      // Load previous 10 messages
      const newStart = Math.max(0, visibleRange.start - VISIBLE_WINDOW);
      setVisibleRange((prev) => ({ ...prev, start: newStart }));

      // Simulate load (in real scenario, this would be data fetch)
      setTimeout(() => setIsLoadingOlder(false), 200);
    }
  }, [visibleRange.start, isLoadingOlder]);

  const visibleMessages = messages.slice(visibleRange.start, visibleRange.end);
  const hasOlderMessages = visibleRange.start > 0;

  return {
    visibleMessages,
    hasOlderMessages,
    isLoadingOlder,
    handleScroll,
    totalMessages: messages.length,
  };
}