import { useEffect, useRef } from "react";

const REFRESH_INTERVAL_MS = 30_000;

/** Reloads live data on an interval while the tab is visible, and on return to it. */
export function useAutoRefresh(refresh: () => void) {
  const latest = useRef(refresh);
  useEffect(() => { latest.current = refresh; }, [refresh]);
  useEffect(() => {
    const run = () => { if (document.visibilityState === "visible") latest.current(); };
    const timer = window.setInterval(run, REFRESH_INTERVAL_MS);
    document.addEventListener("visibilitychange", run);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", run); };
  }, []);
}
