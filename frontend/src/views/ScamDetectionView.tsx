import { useEffect, useState, type CSSProperties } from "react";
import { Cpu, Play, RotateCcw } from "lucide-react";
import { api } from "../api";
import type { ClassificationPrediction } from "../types";
import "./ScamDetectionView.css";

type Metrics = Record<string, unknown>;

const asNumber = (value: unknown): number | null => {
  if (value === null || value === undefined || value === "") return null;
  const number = typeof value === "number" ? value : Number(value);
  return Number.isFinite(number) ? number : null;
};

const formatPercent = (value: unknown) => {
  const number = asNumber(value);
  if (number === null) return "—";
  return `${(number <= 1 ? number * 100 : number).toFixed(2)}%`;
};

const formatMetric = (value: unknown) => {
  const number = asNumber(value);
  return number === null ? null : Math.max(0, Math.min(100, number <= 1 ? number * 100 : number));
};

export function ScamDetectionView() {
  const [text, setText] = useState("");
  const [prediction, setPrediction] = useState<ClassificationPrediction | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [metricsLoading, setMetricsLoading] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadMetrics = async () => {
    setMetricsLoading(true);
    try {
      const response = await api.classificationMetrics();
      setMetrics(response.latest);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Could not load classifier metrics.");
    } finally {
      setMetricsLoading(false);
    }
  };

  useEffect(() => {
    void loadMetrics();
  }, []);

  const handlePredict = async () => {
    setLoading(true);
    setError("");
    setNotice("");
    try {
      setPrediction(await api.predictMessage(text));
    } catch (predictError) {
      setError(predictError instanceof Error ? predictError.message : "Classification failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleTrain = async () => {
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const result = await api.trainClassifier();
      setNotice(String(result.message || "Classifier retraining completed."));
      await loadMetrics();
    } catch (trainError) {
      setError(trainError instanceof Error ? trainError.message : "Classifier retraining failed.");
    } finally {
      setLoading(false);
    }
  };

  const confusion = metrics?.metrics && typeof metrics.metrics === "object"
    ? (metrics.metrics as Record<string, unknown>).confusion_matrix as Record<string, unknown> | undefined
    : undefined;
  const metricItems = [
    { label: "Accuracy", key: "accuracy", detail: "Correct predictions" },
    { label: "Precision", key: "precision", detail: "Correct scam flags" },
    { label: "Recall", key: "recall", detail: "Scams detected" },
    { label: "F1-score", key: "f1_score", detail: "Precision / recall balance" },
  ];
  const available = metrics?.available === true;

  return (
    <div className="model-eval">
      <div className="model-eval__crumb"><span>Model Evaluation</span><span className="model-eval__crumb-current">Classifier</span></div>

      <section className="model-eval__hero">
        <div>
          <div className="model-eval__eyebrow">06 / Model intelligence</div>
          <h1>Model <span>Evaluation.</span></h1>
          <p>Test the scam-message classifier and review the active model’s measured performance.</p>
        </div>
        <button className="model-eval__action" onClick={() => void handleTrain()} disabled={loading}>
          <RotateCcw size={16} className={loading ? "model-eval__spin" : ""} />
          {loading ? "Retraining…" : "Retrain on labelled corpus"}
        </button>
      </section>

      {error && <div className="model-eval__alert model-eval__alert--error" role="alert">{error}</div>}
      {notice && <div className="model-eval__alert" role="status">{notice}</div>}

      <div className="model-eval__grid">
        <section className="model-eval__panel model-eval__entry">
          <div className="model-eval__eyebrow">01 / Test a message</div>
          <h2>Live message classification</h2>
          <p className="model-eval__sub">Evaluate a message independently of cross-report relationship scoring.</p>
          <label className="model-eval__label" htmlFor="model-message">Message text</label>
          <textarea
            id="model-message"
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="Paste a message you want to classify…"
            maxLength={20000}
          />
          <div className="model-eval__entryfoot">
            <span>{text.length.toLocaleString()} characters</span>
            <button className="model-eval__action" onClick={() => void handlePredict()} disabled={loading || text.trim().length < 3}>
              <Play size={14} /> {loading ? "Classifying…" : "Classify message"}
            </button>
          </div>
          <div className="model-eval__result" aria-live="polite">
            {!prediction ? <><strong>{loading ? "Evaluating message" : "Ready for classification"}</strong>{loading ? "The backend is processing the message." : "Results will appear here after the classifier evaluates your message."}</> : prediction.available ? <>
              <strong>Prediction: {prediction.predicted_label || "Unavailable"}</strong>
              <div className="model-eval__resultmeta">
                {prediction.suspicious_probability !== null && <span>Suspicious probability: {formatPercent(prediction.suspicious_probability)}</span>}
                {prediction.model_version && <span>Model: {prediction.model_version}</span>}
              </div>
              <p>{prediction.explanation}</p>
              {prediction.top_features.length > 0 && <div className="model-eval__features">{prediction.top_features.map((feature) => <span key={`${feature.feature}-${feature.direction}`}>{feature.feature}: {feature.contribution > 0 ? "+" : ""}{feature.contribution}</span>)}</div>}
            </> : <><strong>Classifier unavailable</strong>{prediction.explanation}</>}</div>
        </section>

        <section className="model-eval__panel model-eval__metrics">
          <div className="model-eval__eyebrow">02 / Evaluation</div>
          <h2>Active classifier metrics</h2>
          <p className="model-eval__sub">{available ? `${String(metrics?.algorithm || "Classifier")} · ${String(metrics?.version_tag || "Active model")}` : "Latest metrics reported by the classifier service."}</p>
          {metricsLoading ? <div className="model-eval__empty">Loading classifier metrics…</div> : !available ? <div className="model-eval__empty">{String(metrics?.message || "No trained model metrics are available yet.")}</div> : <>
            <div className="model-eval__profile" role="group" aria-label="Active classifier evaluation metrics">
              {metricItems.map((item, index) => {
                const value = formatMetric(metrics?.[item.key]);
                return <div className="model-eval__metric" key={item.key} style={{ "--metric": value ?? 0, "--delay": `${index * 90}ms` } as CSSProperties}>
                  <div className="model-eval__value">{formatPercent(metrics?.[item.key])}</div>
                  <div className="model-eval__label">{item.label}</div>
                  <div className="model-eval__bartrack"><div className="model-eval__bar" /></div>
                  <div className="model-eval__caption">{item.detail}</div>
                </div>;
              })}
            </div>
            <div className="model-eval__smallstats">
              <div><span className="model-eval__label">False positive rate</span><strong>{formatPercent(metrics?.false_positive_rate)}</strong><small>Legitimate messages incorrectly flagged.</small></div>
              <div><span className="model-eval__label">Train / test split</span><strong>{String(metrics?.train_size ?? "—")} / {String(metrics?.test_size ?? "—")}</strong><small>Counts reported by the active model.</small></div>
            </div>
          </>}
        </section>
      </div>

      <section className="model-eval__panel model-eval__confusion">
        <div>
          <div className="model-eval__eyebrow">03 / Prediction breakdown</div>
          <h2>Confusion matrix</h2>
          <p>Measured true and false predictions reported by the active classifier.</p>
        </div>
        {!metricsLoading && available && confusion ? <div className="model-eval__matrix" aria-label="Confusion matrix">
          <div /><div className="model-eval__matrixhead">Predicted<br />legitimate</div><div className="model-eval__matrixhead">Predicted<br />scam</div>
          <div className="model-eval__matrixhead">Actual<br />legitimate</div><div className="model-eval__matrixcell"><strong>{String(confusion.tn ?? "—")}</strong><span>True negative</span></div><div className="model-eval__matrixcell model-eval__matrixcell--error"><strong>{String(confusion.fp ?? "—")}</strong><span>False positive</span></div>
          <div className="model-eval__matrixhead">Actual<br />scam</div><div className="model-eval__matrixcell model-eval__matrixcell--error"><strong>{String(confusion.fn ?? "—")}</strong><span>False negative</span></div><div className="model-eval__matrixcell"><strong>{String(confusion.tp ?? "—")}</strong><span>True positive</span></div>
        </div> : <div className="model-eval__matrix-empty">{metricsLoading ? "Loading measured confusion matrix…" : "No confusion matrix is available from the current model."}</div>}
      </section>

      <div className="model-eval__foot"><Cpu size={13} /> Classifier results and metrics are supplied by the connected model service.</div>
    </div>
  );
}
