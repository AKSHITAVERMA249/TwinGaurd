import { useEffect, useState } from "react";
import { useTwinStream } from "../store/useTwinStream";
import type { ExplainResponse } from "../types/twin";

interface ExplainBoxProps {
  partId: string;
}

export function ExplainBox({ partId }: ExplainBoxProps) {
  const { displayMessage, isHistorical, scrubTs, fetchExplain } = useTwinStream();
  const [explain, setExplain] = useState<ExplainResponse | null>(null);
  const [showRuleText, setShowRuleText] = useState(false);

  const tsArg = isHistorical ? (scrubTs ?? displayMessage?.ts ?? null) : null;
  const msgTs = displayMessage?.ts ?? null;

  useEffect(() => {
    let cancelled = false;
    void fetchExplain(partId, tsArg).then((res) => {
      if (!cancelled && res) setExplain(res);
    });
    return () => {
      cancelled = true;
    };
  }, [partId, tsArg, msgTs, fetchExplain]);

  if (!explain) {
    return <div className="tg-why-slot">Loading explanation...</div>;
  }

  const isAi = explain.provenance.startsWith("AI-WORDED");
  const shownText = showRuleText ? explain.rule_based_text : explain.summary_text;

  return (
    <div className="tg-why-box">
      <div className="tg-why-header">
        <span className="tg-why-title">WHY?</span>
        <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
          <span
            className={`tg-prov-badge ${isAi ? "tg-prov--ai" : "tg-prov--rule"}`}
          >
            {explain.provenance}
          </span>
          {isAi && (
            <button
              type="button"
              className="tg-btn tg-btn--sm"
              onClick={() => setShowRuleText((v) => !v)}
            >
              {showRuleText ? "Show AI" : "Rule text"}
            </button>
          )}
        </div>
      </div>

      <p className="tg-why-text">{shownText}</p>

      {explain.contributing_factors.length > 0 && (
        <div className="tg-why-section">
          <div className="tg-why-label">Contributing Factors</div>
          {explain.contributing_factors.map((f, idx) => (
            <div key={idx} className="tg-why-item">
              {f.type === "health_factor" ? (
                <span>
                  {f.factor?.toUpperCase()} ({((f.weight ?? 0) * 100).toFixed(0)}%): sub-score{" "}
                  {f.sub_score} (-{f.reduction} pts)
                </span>
              ) : (
                <span>
                  {f.level} · {f.sensor}: {f.value} {f.unit} (thr {f.threshold} {f.unit}) [{f.reason_code}]
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      {explain.recommended_actions.length > 0 && (
        <div className="tg-why-section">
          <div className="tg-why-label">Recommended Actions</div>
          {explain.recommended_actions.map((a, idx) => (
            <div key={idx} className="tg-why-action">
              <div>
                <strong>[{a.urgency}]</strong> {a.action}
              </div>
              <div className="tg-panel-sub">Source: {a.source}</div>
            </div>
          ))}
        </div>
      )}

      <div className="tg-why-qual">
        Input quality: {explain.data_quality.join(", ") || "—"}
      </div>
    </div>
  );
}
