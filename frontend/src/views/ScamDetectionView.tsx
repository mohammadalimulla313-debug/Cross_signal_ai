import { useEffect, useState } from "react";
import { Cpu, Play, ShieldAlert } from "lucide-react";
import { api } from "../api";
import type { ClassificationPrediction } from "../types";

export function ScamDetectionView() {
  const [text, setText] = useState(
    "URGENT: Your Bank of America account has been locked. Verify identity immediately at https://bofa-verify-portal.xyz/login"
  );
  const [prediction, setPrediction] = useState<ClassificationPrediction | null>(null);
  const [metrics, setMetrics] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);

  const loadMetrics = () => {
    void api.classificationMetrics().then((res) => setMetrics(res.latest));
  };

  useEffect(() => {
    loadMetrics();
  }, []);

  const handlePredict = async () => {
    setLoading(true);
    try {
      const res = await api.predictMessage(text);
      setPrediction(res);
    } finally {
      setLoading(false);
    }
  };

  const handleTrain = async () => {
    setLoading(true);
    try {
      await api.trainClassifier();
      loadMetrics();
    } finally {
      setLoading(false);
    }
  };

  const cm = (metrics?.metrics as Record<string, Record<string, number>> | undefined)?.confusion_matrix;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Scam Message Classification (ML)</h1>
          <div className="page-sub">
            TF-IDF + Logistic Regression classifier — strictly independent from cross-report relationship scoring
          </div>
        </div>
        <button className="btn btn-primary" onClick={() => void handleTrain()} disabled={loading}>
          <Cpu size={15} /> Retrain on Labelled Corpus
        </button>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">
            <ShieldAlert size={16} color="#3b82f6" /> Live Message Classification
          </div>
          <textarea
            className="textarea"
            rows={5}
            style={{ width: "100%", marginTop: 10 }}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button
            className="btn btn-primary"
            style={{ marginTop: 10 }}
            onClick={() => void handlePredict()}
            disabled={loading || text.trim().length < 3}
          >
            <Play size={14} /> Classify Message
          </button>

          {prediction && (
            <div style={{ marginTop: 14, padding: 12, background: "var(--bg-subtle)", borderRadius: 8 }}>
              {!prediction.available ? (
                <div className="muted">{prediction.explanation}</div>
              ) : (
                <>
                  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                    <span
                      className={`badge ${
                        prediction.predicted_label === "suspicious" ? "badge-red" : "badge-green"
                      }`}
                    >
                      {prediction.predicted_label}
                    </span>
                    <span className="mono">
                      Probability: {prediction.suspicious_probability?.toFixed(4)}
                    </span>
                    <span className="badge badge-blue">{prediction.model_version}</span>
                  </div>
                  <div className="muted" style={{ marginTop: 8 }}>
                    {prediction.explanation}
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 10 }}>
                    {prediction.top_features.map((f) => (
                      <span
                        key={f.feature}
                        className={`badge ${f.contribution >= 0 ? "badge-red" : "badge-green"}`}
                      >
                        {f.feature}: {f.contribution > 0 ? "+" : ""}
                        {f.contribution}
                      </span>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-title">Active Classifier Evaluation Metrics</div>
          {!metrics || !metrics.available ? (
            <div className="muted" style={{ marginTop: 10 }}>
              No trained model recorded yet. Click Retrain on Labelled Corpus.
            </div>
          ) : (
            <div style={{ marginTop: 10, display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="muted">
                Version: <span className="mono">{String(metrics.version_tag)}</span> · Algorithm:{" "}
                {String(metrics.algorithm)}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8 }}>
                <div className="card" style={{ padding: 10 }}>
                  <div className="muted">Accuracy</div>
                  <div className="mono" style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                    {Number(metrics.accuracy).toFixed(4)}
                  </div>
                </div>
                <div className="card" style={{ padding: 10 }}>
                  <div className="muted">Precision</div>
                  <div className="mono" style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                    {Number(metrics.precision).toFixed(4)}
                  </div>
                </div>
                <div className="card" style={{ padding: 10 }}>
                  <div className="muted">Recall</div>
                  <div className="mono" style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                    {Number(metrics.recall).toFixed(4)}
                  </div>
                </div>
                <div className="card" style={{ padding: 10 }}>
                  <div className="muted">F1-Score</div>
                  <div className="mono" style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                    {Number(metrics.f1_score).toFixed(4)}
                  </div>
                </div>
                <div className="card" style={{ padding: 10 }}>
                  <div className="muted">False Positive Rate</div>
                  <div className="mono" style={{ fontSize: "1.1rem", fontWeight: 700 }}>
                    {Number(metrics.false_positive_rate).toFixed(4)}
                  </div>
                </div>
                <div className="card" style={{ padding: 10 }}>
                  <div className="muted">Split (Train/Test)</div>
                  <div className="mono" style={{ fontSize: "1.05rem", fontWeight: 700 }}>
                    {String(metrics.train_size)} / {String(metrics.test_size)}
                  </div>
                </div>
              </div>
              {cm && (
                <div className="muted">
                  Confusion Matrix — TN: {cm.tn}, FP: {cm.fp}, FN: {cm.fn}, TP: {cm.tp}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
