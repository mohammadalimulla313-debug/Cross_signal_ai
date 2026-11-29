import { useEffect, useState } from "react";
import { Bookmark, Plus, Trash2 } from "lucide-react";
import { api } from "../api";
import type { NavSection, SavedViewItem } from "../types";

interface Props {
  onApplyView: (section: NavSection) => void;
}

export function SavedViewsView({ onApplyView }: Props) {
  const [views, setViews] = useState<SavedViewItem[]>([]);
  const [name, setName] = useState("");
  const [section, setSection] = useState<NavSection>("correlation");
  const [filterJson, setFilterJson] = useState('{"priority_tier":"high"}');

  const load = async () => {
    const res = await api.listSavedViews();
    setViews(res.items);
  };

  useEffect(() => {
    void load();
  }, []);

  const handleSave = async () => {
    if (name.trim().length < 2) return;
    let parsed: Record<string, unknown> = {};
    try {
      parsed = JSON.parse(filterJson);
    } catch {
      parsed = {};
    }
    await api.createSavedView({ name: name.trim(), target_section: section, filters: parsed });
    setName("");
    await load();
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Saved Investigation Views</h1>
          <div className="page-sub">Save, rename, and apply reusable investigation filters across modules</div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title">
          <Bookmark size={16} color="#3b82f6" /> Save New View
        </div>
        <div className="controls-row" style={{ marginTop: 8, marginBottom: 0 }}>
          <input className="input" placeholder="View name (e.g., High-Priority SMS)" value={name} onChange={(e) => setName(e.target.value)} />
          <select className="select" value={section} onChange={(e) => setSection(e.target.value as NavSection)}>
            <option value="correlation">Cross-Channel Correlation</option>
            <option value="analysis">Reports</option>
            <option value="entities">Entity Intelligence</option>
            <option value="cases">Investigation Cases</option>
            <option value="graph">Evidence Graph</option>
          </select>
          <input className="input mono" style={{ flex: 1 }} value={filterJson} onChange={(e) => setFilterJson(e.target.value)} />
          <button className="btn btn-primary btn-sm" onClick={() => void handleSave()}>
            <Plus size={14} /> Save View
          </button>
        </div>
      </div>

      <div className="card">
        {views.length === 0 ? (
          <div className="muted">No saved views yet. Create one above.</div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {views.map((v) => (
              <div
                key={v.id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: 10,
                  background: "var(--bg-subtle)",
                  borderRadius: 8,
                }}
              >
                <div>
                  <strong>{v.name}</strong> · <span className="badge badge-blue">{v.target_section}</span>
                  <div className="mono muted" style={{ marginTop: 3 }}>{JSON.stringify(v.filters)}</div>
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  <button className="btn btn-primary btn-sm" onClick={() => onApplyView(v.target_section as NavSection)}>
                    Apply View
                  </button>
                  <button
                    className="btn btn-danger btn-sm"
                    onClick={() => void api.deleteSavedView(v.id).then(() => void load())}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
