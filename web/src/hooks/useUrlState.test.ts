// @vitest-environment happy-dom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useUrlState } from "./useUrlState";

describe("useUrlState", () => {
  beforeEach(() => {
    window.history.replaceState(null, "", "/");
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("initializes controls from the current URL hash", () => {
    window.history.replaceState(
      null,
      "",
      "/#city=sf&spot=sf-123&class=standard&now=1&filter=great",
    );

    const { result } = renderHook(() => useUrlState());
    expect(result.current.city).toBe("sf");
    expect(result.current.selectedId).toBe("sf-123");
    expect(result.current.droneClass).toBe("standard");
    expect(result.current.flyableNow).toBe(true);
    expect(result.current.filter).toBe("great");
  });

  it("updates state and writes the hash via history.replaceState on each setter", () => {
    const replaceSpy = vi.spyOn(window.history, "replaceState");
    const { result } = renderHook(() => useUrlState());

    act(() => {
      result.current.setSelectedId("spot-a");
    });
    expect(result.current.selectedId).toBe("spot-a");
    expect(window.location.hash).toBe("#spot=spot-a");

    act(() => {
      result.current.setDroneClass("standard");
    });
    expect(result.current.droneClass).toBe("standard");
    expect(window.location.hash).toBe("#spot=spot-a&class=standard");

    act(() => {
      result.current.setFlyableNow(true);
    });
    expect(result.current.flyableNow).toBe(true);
    expect(window.location.hash).toBe("#spot=spot-a&class=standard&now=1");

    act(() => {
      result.current.setFilter("club");
    });
    expect(result.current.filter).toBe("club");
    expect(window.location.hash).toBe(
      "#spot=spot-a&class=standard&now=1&filter=club",
    );

    const callsBeforeNoop = replaceSpy.mock.calls.length;
    act(() => {
      result.current.setFilter("club");
    });
    expect(replaceSpy.mock.calls.length).toBe(callsBeforeNoop);

    // Switching cities clears any previously selected spot ID
    act(() => {
      result.current.setCity("sf");
    });
    expect(result.current.city).toBe("sf");
    expect(result.current.selectedId).toBeNull();
    expect(window.location.hash).toBe("#city=sf&class=standard&now=1&filter=club");
  });

  it("syncs state when the browser fires hashchange and cleans up listener on unmount", () => {
    const removeListenerSpy = vi.spyOn(window, "removeEventListener");
    const { result, unmount } = renderHook(() => useUrlState());

    act(() => {
      window.location.hash = "#spot=foco-9&filter=ok&now=1";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });

    expect(result.current.selectedId).toBe("foco-9");
    expect(result.current.filter).toBe("ok");
    expect(result.current.flyableNow).toBe(true);

    unmount();
    expect(removeListenerSpy).toHaveBeenCalledWith(
      "hashchange",
      expect.any(Function),
    );
  });
});
