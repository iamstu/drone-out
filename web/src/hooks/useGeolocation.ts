import { useCallback, useState } from "react";

/** Browser GPS coordinates from navigator.geolocation; used for distance sort & map dot. */
export interface UserLocation {
  lon: number;
  lat: number;
}

export interface GeolocationState {
  location: UserLocation | null;
  loading: boolean;
  error: string | null; // Shown as a non-blocking banner if permission denied or unavailable
  locate: () => void;
}

export function useGeolocation(): GeolocationState {
  const [location, setLocation] = useState<UserLocation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const locate = useCallback(() => {
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
      setError("Geolocation is not supported in this browser.");
      return;
    }
    setLoading(true);
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocation({
          lon: pos.coords.longitude,
          lat: pos.coords.latitude,
        });
        setLoading(false);
      },
      (err) => {
        setError(
          err.code === err.PERMISSION_DENIED
            ? "Location permission denied — centered on Fort Collins."
            : "Could not determine your location.",
        );
        setLoading(false);
      },
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 60_000 },
    );
  }, []);

  return { location, loading, error, locate };
}
