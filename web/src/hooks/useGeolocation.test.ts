// @vitest-environment happy-dom
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useGeolocation } from "./useGeolocation";

describe("useGeolocation", () => {
  const originalGeolocation = navigator.geolocation;

  afterEach(() => {
    Object.defineProperty(navigator, "geolocation", {
      value: originalGeolocation,
      configurable: true,
    });
  });

  it("sets coordinates and clears loading when getCurrentPosition succeeds", () => {
    const getCurrentPosition = vi.fn((onSuccess: PositionCallback) => {
      onSuccess({
        coords: {
          latitude: 40.5853,
          longitude: -105.0844,
          accuracy: 10,
          altitude: null,
          altitudeAccuracy: null,
          heading: null,
          speed: null,
          toJSON: () => ({}),
        },
        timestamp: Date.now(),
        toJSON: () => ({}),
      });
    });
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });

    const { result } = renderHook(() => useGeolocation());
    expect(result.current.location).toBeNull();
    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBeNull();

    act(() => {
      result.current.locate();
    });

    expect(result.current.location).toEqual({ lon: -105.0844, lat: 40.5853 });
    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("reports a friendly permission-denied error", () => {
    const getCurrentPosition = vi.fn(
      (_onSuccess: PositionCallback, onError?: PositionErrorCallback) => {
        onError?.({
          code: 1,
          PERMISSION_DENIED: 1,
          POSITION_UNAVAILABLE: 2,
          TIMEOUT: 3,
          message: "User denied",
        });
      },
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });

    const { result } = renderHook(() => useGeolocation());
    act(() => {
      result.current.locate();
    });

    expect(result.current.location).toBeNull();
    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBe(
      "Location permission denied - centered on Fort Collins.",
    );

    const sfHook = renderHook(() => useGeolocation("San Francisco"));
    act(() => {
      sfHook.result.current.locate();
    });
    expect(sfHook.result.current.error).toBe(
      "Location permission denied - centered on San Francisco.",
    );
  });

  it("reports a generic error for non-permission geolocation failures", () => {
    const getCurrentPosition = vi.fn(
      (_onSuccess: PositionCallback, onError?: PositionErrorCallback) => {
        onError?.({
          code: 2,
          PERMISSION_DENIED: 1,
          POSITION_UNAVAILABLE: 2,
          TIMEOUT: 3,
          message: "Unavailable",
        });
      },
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });

    const { result } = renderHook(() => useGeolocation());
    act(() => {
      result.current.locate();
    });

    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBe("Could not determine your location.");
  });

  it("reports unsupported when geolocation is missing from navigator", () => {
    const originalNavigator = globalThis.navigator;
    vi.stubGlobal("navigator", {});

    const { result } = renderHook(() => useGeolocation());
    act(() => {
      result.current.locate();
    });

    expect(result.current.error).toBe(
      "Geolocation is not supported in this browser.",
    );
    expect(result.current.loading).toBe(false);

    vi.stubGlobal("navigator", originalNavigator);
  });
});
