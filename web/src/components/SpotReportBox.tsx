import { useState, type ReactElement } from "react";
import { useCopyFeedback } from "../hooks/useCopyFeedback";
import styles from "./SpotSheet.module.css";

interface SpotReportBoxProps {
  spotId: string;
  spotName: string;
  lon: number;
  lat: number;
}

const ISSUE_PRESETS = [
  "Local 'No Drones' sign posted",
  "Locked gate or private access",
  "New construction or overhead wire",
  "Heavy crowds / active event",
] as const;

/** Expandable ground-truth issue report generator producing a `pipeline/overrides.json` snippet. */
export function SpotReportBox({
  spotId,
  spotName,
  lon,
  lat,
}: SpotReportBoxProps): ReactElement {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<string>(ISSUE_PRESETS[0]);
  const [note, setNote] = useState("");
  const { copied, copy } = useCopyFeedback();

  const handleCopyReport = (): void => {
    const today = new Date().toISOString().slice(0, 10);
    const fullNote = note.trim() ? `${reason}: ${note.trim()}` : reason;
    // Keys match the snake_case schema expected by pipeline/overrides.json
    const overrideEntry = {
      spot_id: spotId,
      force_nofly: reason.includes("No Drones") || reason.includes("Locked"),
      note: fullNote,
      reported_at: today,
    };
    copy(
      [
        "Drone Out Spot Report",
        `Spot: ${spotName} (${spotId})`,
        `Coords: ${lat.toFixed(5)}, ${lon.toFixed(5)}`,
        `Issue: ${fullNote}`,
        "",
        "pipeline/overrides.json snippet:",
        JSON.stringify(overrideEntry, null, 2),
      ].join("\n"),
    );
  };

  return (
    <section className={styles.reportBox}>
      <button
        type="button"
        className={styles.reportToggle}
        aria-expanded={open}
        onClick={() => setOpen((wasOpen) => !wasOpen)}
      >
        {open
          ? "Hide issue report \u25B4"
          : "Spot outdated? Report an issue \u25BE"}
      </button>

      {open && (
        <div className={styles.reportBody}>
          <p className={styles.reportHint}>
            Saw a new "No Drones" sign, locked gate, or construction? Copy a
            ground-truth report to add to <code>pipeline/overrides.json</code>.
          </p>
          <label className={styles.reportLabel}>
            Issue type
            <select
              className={styles.reportSelect}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            >
              {ISSUE_PRESETS.map((preset) => (
                <option key={preset} value={preset}>
                  {preset}
                </option>
              ))}
            </select>
          </label>
          <label className={styles.reportLabel}>
            Details (optional)
            <input
              type="text"
              className={styles.reportInput}
              placeholder="e.g. Fence up on south field through June"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>
          <button
            type="button"
            className={styles.reportBtn}
            onClick={handleCopyReport}
          >
            {copied
              ? "Report & override JSON copied \u2713"
              : "Copy ground-truth report"}
          </button>
        </div>
      )}
    </section>
  );
}
