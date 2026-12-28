import type { RunStatus } from "../types/api";

export function StatusBadge({ status }: { status: RunStatus }) {
  return <span className={`badge badge-${status}`}>{status.replace("_", " ")}</span>;
}
