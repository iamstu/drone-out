import { useCallback, useEffect, useRef, useState } from "react";

const COPY_FEEDBACK_MS = 2000;

/** Copy text to clipboard and expose a temporary `copied` flag for button feedback. */
export function useCopyFeedback(): {
  copied: boolean;
  copy: (text: string) => void;
} {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return (): void => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const copy = useCallback((text: string) => {
    if (typeof navigator === "undefined" || !("clipboard" in navigator)) return;
    void navigator.clipboard
      .writeText(text)
      .then(() => {
        setCopied(true);
        if (timerRef.current) clearTimeout(timerRef.current);
        timerRef.current = setTimeout(() => setCopied(false), COPY_FEEDBACK_MS);
      })
      .catch(() => {
        setCopied(false);
      });
  }, []);

  return { copied, copy };
}
