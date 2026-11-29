import { useEffect, useState } from "react";
import { BarChart3, Play } from "lucide-react";
import { api } from "../api";

export function PerformanceView() {
  const [evalData, setEvalData] = useState<Record<string, unknown> | null>(null);
  const [running, setRunning] = useState(false);

  const load = async () => {
    const res = await api.getEvaluationResults();
    setEvalData(res);
  };

  useEffect(() => {
    void load();
  }, []);

  const handleRun = async () => {
    setRunning(true);
    try {
      const res = await api.runEvaluation();
      setEvalData({ ...res, available: true });
    } finally {
      setRunning(false);
    }
  };

  const ablation = (evalData?.relationship_ablation as Record<string, unknown>[] | undefined) || [];
  const entityEval =
    (evalData?.entity_extraction_evaluation as Record<string, unknown>[] | undefined) || [];
  const clustering = evalData?.clustering_evaluation as Record<string, unknown> | undefined;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Model Performance &amp; Experimental Evaluation</h1>
          <div className="page-sub">
            Actual measured precision, recall, F1, PR-AUC, hard-negative FPR, and Adjusted Rand Index (ARI)
          </div>
        </div>
        <button className="btn btn-primary" onClick={() => void handleRun()} disabled={running}>
          <Play size={14} /> {running ? "Evaluating..." : "Run Benchmark Evaluation"}
        </button>
      </div>

      {!evalData || evalData.available === false ? (
        <div className="card">
          <div className="muted">
            {String(evalData?.message || "Click Run Benchmark Evaluation to compute real experimental results.")}
          </div>
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="card">
            <div className="card-title">
              <BarChart3 size={16} color="#3b82f6" /> Relationship Detection Ablation Study (Positive vs Hard Negatives)
            </div>
            <div className="muted" style={{ marginBottom: 10 }}>
              Scope: {String(evalData.benchmark_scope)} · Semantic Engine:{" "}
              <span className="mono">{String(evalData.semantic_model_version)}</span> · Positive Pairs:{" "}
              {String(evalData.positive_pairs)} / {String(evalData.total_pairs)} · Hard Negatives:{" "}
              {String(evalData.hard_negative_pairs)}
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Method</th>
                    <th>Precision</th>
                    <th>Recall</th>
                    <th>F1-Score</th>
                    <th>PR-AUC</th>
                    <th>Hard-Negative FPR</th>
                  </tr>
                </thead>
                <tbody>
                  {ablation.map((row) => (
                    <tr key={String(row.method)}>
                      <td><strong>{String(row.method)}</strong></td>
                      <td className="mono">{Number(row.precision).toFixed(4)}</td>
                      <td className="mono">{Number(row.recall).toFixed(4)}</td>
                      <td className="mono">{Number(row.f1_score).toFixed(4)}</td>
                      <td className="mono">{Number(row.pr_auc).toFixed(4)}</td>
                      <td className="mono">{Number(row.hard_negative_fpr).toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-title">Entity Extraction Evaluation by Type</div>
              <div className="table-wrap" style={{ marginTop: 10 }}>
                <table>
                  <thead>
                    <tr>
                      <th>Entity Type</th>
                      <th>TP</th>
                      <th>FP</th>
                      <th>FN</th>
                      <th>Precision</th>
                      <th>Recall</th>
                      <th>F1</th>
                    </tr>
                  </thead>
                  <tbody>
                    {entityEval.map((e) => (
                      <tr key={String(e.entity_type)}>
                        <td className="mono">{String(e.entity_type)}</td>
                        <td className="mono">{String(e.tp)}</td>
                        <td className="mono">{String(e.fp)}</td>
                        <td className="mono">{String(e.fn)}</td>
                        <td className="mono">{Number(e.precision).toFixed(4)}</td>
                        <td className="mono">{Number(e.recall).toFixed(4)}</td>
                        <td className="mono">{Number(e.f1_score).toFixed(4)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Incident Clustering Quality</div>
              {clustering && (
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginTop: 12 }}>
                  <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                    <div className="muted">Adjusted Rand Index (ARI)</div>
                    <div className="mono" style={{ fontSize: "1.4rem", fontWeight: 700, color: "#4ade80" }}>
                      {Number(clustering.adjusted_rand_index).toFixed(4)}
                    </div>
                  </div>
                  <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                    <div className="muted">Clusters (Predicted / True)</div>
                    <div className="mono" style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                      {String(clustering.predicted_clusters)} / {String(clustering.true_campaigns)}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
