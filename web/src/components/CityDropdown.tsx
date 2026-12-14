import { useEffect, useRef, useState, type ReactElement } from "react";
import { CITIES, getCityBySlug, type CitySlug } from "../lib/cities";
import styles from "./CityDropdown.module.css";

interface CityDropdownProps {
  value: CitySlug;
  onChange: (city: CitySlug) => void;
}

/** Compact city switcher dropdown placed under the Drone Out brand title. */
export function CityDropdown({
  value,
  onChange,
}: CityDropdownProps): ReactElement {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const activeCity = getCityBySlug(value);

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: MouseEvent): void => {
      if (
        wrapRef.current &&
        event.target instanceof Node &&
        !wrapRef.current.contains(event.target)
      ) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent): void => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return (): void => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={wrapRef} className={styles.wrap}>
      <button
        type="button"
        className={styles.trigger}
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label={`Select city (current: ${activeCity.displayName})`}
        onClick={() => setOpen((wasOpen) => !wasOpen)}
      >
        <span>{activeCity.displayName}</span>
        <span className={styles.chevron} aria-hidden="true">
          {open ? "\u25B4" : "\u25BE"}
        </span>
      </button>

      {open && (
        <div className={styles.menu} role="listbox" aria-label="Select city">
          {CITIES.map((city) => {
            const isSelected = city.slug === value;
            return (
              <button
                key={city.slug}
                type="button"
                role="option"
                aria-selected={isSelected}
                className={`${styles.option} ${isSelected ? styles.optionActive : ""}`}
                onClick={() => {
                  onChange(city.slug);
                  setOpen(false);
                }}
              >
                <span>{city.displayName}</span>
                {isSelected && <span aria-hidden="true">{"\u2713"}</span>}
              </button>
            );
          })}
          <div className={styles.divider} role="separator" />
          <div className={styles.comingSoon} aria-disabled="true">
            More locations coming soon
          </div>
        </div>
      )}
    </div>
  );
}
