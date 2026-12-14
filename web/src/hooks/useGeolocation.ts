import { useCallback, useState } from "react";
import { TIME_MS } from "../lib/constants";

/** Browser GPS coordinates from navigator.geolocation; used for distance sort & map dot. */
export interface UserLocation {
  lon: number;
  lat: number;
}

interface GeolocationState {
  location: UserLocation | null;
  loading: boolean;
  error: string | null; // Shown as a non-blocking banner if permission denied or unavailable
  locate: () => void;
}

export function useGeolocation(
  fallbackCityName = "Fort Collins",
): GeolocationState {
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
      (position) => {
        setLocation({
          lon: position.coords.longitude,
          lat: position.coords.latitude,
        });
        setLoading(false);
      },
      (geoError) => {
        setError(
          geoError.code === geoError.PERMISSION_DENIED
            ? `Location permission denied - centered on ${fallbackCityName}.`
            : "Could not determine your location.",
        );
        setLoading(false);
      },
      {
        enableHighAccuracy: false,
        timeout: TIME_MS.fetchTimeout,
        maximumAge: 60_000,
      },
    );
  }, [fallbackCityName]);

  return { location, loading, error, locate };
}
