// @vitest-environment happy-dom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useCopyFeedback } from "./useCopyFeedback";

describe("useCopyFeedback", () => {
  const originalClipboard = navigator.clipboard;

  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    Object.defineProperty(navigator, "clipboard", {
      value: originalClipboard,
      configurable: true,
    });
  });

  it("sets copied to true after clipboard write succeeds and resets after 2 seconds", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const { result } = renderHook(() => useCopyFeedback());
    expect(result.current.copied).toBe(false);

    await act(async () => {
      result.current.copy("https://example.com/#spot=1");
      await Promise.resolve();
    });

    expect(writeText).toHaveBeenCalledWith("https://example.com/#spot=1");
    expect(result.current.copied).toBe(true);

    act(() => {
      vi.advanceTimersByTime(1999);
    });
    expect(result.current.copied).toBe(true);

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(result.current.copied).toBe(false);
  });

  it("resets the countdown when copy is triggered again before expiry", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const { result } = renderHook(() => useCopyFeedback());

    await act(async () => {
      result.current.copy("first");
      await Promise.resolve();
    });
    act(() => {
      vi.advanceTimersByTime(1500);
    });

    await act(async () => {
      result.current.copy("second");
      await Promise.resolve();
    });
    act(() => {
      vi.advanceTimersByTime(1500);
    });
    expect(result.current.copied).toBe(true);

    act(() => {
      vi.advanceTimersByTime(500);
    });
    expect(result.current.copied).toBe(false);
  });

  it("sets copied to false if clipboard write rejects", async () => {
    const writeText = vi.fn().mockRejectedValue(new Error("denied"));
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const { result } = renderHook(() => useCopyFeedback());

    await act(async () => {
      result.current.copy("blocked");
      await Promise.resolve();
    });

    expect(result.current.copied).toBe(false);
  });

  it("is a no-op when navigator.clipboard is missing", () => {
    const originalNavigator = globalThis.navigator;
    vi.stubGlobal("navigator", {});

    const { result } = renderHook(() => useCopyFeedback());
    act(() => {
      result.current.copy("noop");
    });

    expect(result.current.copied).toBe(false);
    vi.stubGlobal("navigator", originalNavigator);
  });

  it("clears a pending reset timer on unmount", async () => {
    const clearTimeoutSpy = vi.spyOn(globalThis, "clearTimeout");
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const { result, unmount } = renderHook(() => useCopyFeedback());
    await act(async () => {
      result.current.copy("cleanup");
      await Promise.resolve();
    });

    unmount();
    expect(clearTimeoutSpy).toHaveBeenCalled();
    clearTimeoutSpy.mockRestore();
  });
});
