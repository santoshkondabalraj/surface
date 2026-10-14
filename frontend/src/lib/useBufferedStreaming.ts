import { useCallback, useRef, useEffect } from "react";

export function useBufferedStreaming(
  onBufferedText: (text: string) => void,
  bufferDelayMs: number = 50
) {
  const bufferRef = useRef<string>("");
  const timerRef = useRef<NodeJS.Timeout | null>(null);

  const flushBuffer = useCallback(() => {
    if (bufferRef.current) {
      onBufferedText(bufferRef.current);
      bufferRef.current = "";
    }
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, [onBufferedText]);

  const handleDelta = useCallback(
    (delta: string) => {
      bufferRef.current += delta;

      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }

      timerRef.current = setTimeout(flushBuffer, bufferDelayMs);
    },
    [bufferDelayMs, flushBuffer]
  );

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
      flushBuffer();
    };
  }, [flushBuffer]);

  return { handleDelta, flushBuffer };
}
