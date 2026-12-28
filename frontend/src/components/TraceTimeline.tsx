import type { TraceEvent } from "../types/api";

export function TraceTimeline({ traces }: { traces: TraceEvent[] }) {
  if (!traces.length) {
    return <p className="muted">No trace events recorded yet.</p>;
  }
  return (
    <div className="trace-list" role="list" aria-label="Structured trace events">
      {traces.map((ev) => (
        <div key={ev.id} className="trace-item" role="listitem">
          <div className="trace-header">
            <span className="trace-seq">#{ev.sequence}</span>
            <strong className="trace-type">{ev.event_type}</strong>
            {ev.call_id && <span className="trace-meta">call:{ev.call_id}</span>}
            {ev.attempt !== null && <span className="trace-meta">attempt:{ev.attempt}</span>}
            {ev.duration_ms !== null && <span className="trace-meta">{ev.duration_ms} ms</span>}
            <span className="trace-time">{new Date(ev.timestamp).toLocaleTimeString()}</span>
          </div>
          <pre className="trace-payload">{JSON.stringify(ev.payload, null, 2)}</pre>
        </div>
      ))}
    </div>
  );
}
