import type { RunRecord } from "../types/api";

export function ResultViewer({ run }: { run: RunRecord }) {
  const res = run.result_json;
  if (!res) {
    return <p className="muted">No result payload yet.</p>;
  }

  if (run.task_type === "benchmark" && res.summary) {
    return (
      <div className="result-block">
        <p className="muted">
          Evaluated <strong>{res.items_evaluated}</strong> items ({res.results_label}).
        </p>
        <table className="data-table">
          <thead>
            <tr>
              <th>Mode</th>
              <th>Correct</th>
              <th>Accuracy</th>
              <th>Failures</th>
              <th>Mean Latency (ms)</th>
              <th>Median Latency (ms)</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(res.summary).map(([mode, m]: [string, any]) => (
              <tr key={mode}>
                <td><strong>{mode}</strong></td>
                <td>{m.correct} / {m.total}</td>
                <td>{(m.accuracy * 100).toFixed(1)}%</td>
                <td>{m.failures}</td>
                <td>{m.mean_latency_ms}</td>
                <td>{m.median_latency_ms}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="result-block">
      {res.answer !== undefined && (
        <div className="answer-box">
          <span className="label">Final Answer</span>
          <div className="answer-value">{String(res.answer)}</div>
        </div>
      )}

      {res.verifier && (
        <div className={`verifier-box ${res.verifier.pass ? "pass" : "fail"}`}>
          <strong>Verifier Verdict: {res.verifier.pass ? "PASS" : "FAIL"}</strong>
          <p>{res.verifier.reason}</p>
          <small className="muted">{res.verifier.disclaimer}</small>
        </div>
      )}

      {res.vote_spread && (
        <div className="sub-block">
          <h4>Vote Spread (n={res.samples_requested}, temp={res.temperature}, confidence={(res.confidence * 100).toFixed(1)}%)</h4>
          <ul>
            {Object.entries(res.vote_spread).map(([ans, votes]) => (
              <li key={ans}>
                <code>{ans}</code>: <strong>{String(votes)}</strong> vote(s)
              </li>
            ))}
          </ul>
          {res.is_tie && <p className="muted">Tie resolved deterministically via {res.tie_policy}.</p>}
        </div>
      )}

      {Array.isArray(res.reasoning_steps) && (
        <div className="sub-block">
          <h4>Structured Reasoning Summary</h4>
          <ol>
            {res.reasoning_steps.map((s: string, idx: number) => (
              <li key={idx}>{s}</li>
            ))}
          </ol>
        </div>
      )}

      {Array.isArray(res.trajectory) && (
        <div className="sub-block">
          <h4>ReAct Trajectory ({res.steps_used} / {res.max_steps} steps)</h4>
          {res.trajectory.map((step: any) => (
            <div key={step.step} className="react-step">
              <div><strong>Step {step.step} — Thought:</strong> {step.thought}</div>
              <div><strong>Action:</strong> <code>{step.action}</code> <code>{JSON.stringify(step.action_input)}</code></div>
              {step.observation !== null && <div><strong>Observation:</strong> <code>{step.observation}</code></div>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
