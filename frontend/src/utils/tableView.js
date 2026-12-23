import { useState, useRef, useMemo } from "react";

// ── Bảng dùng chung: sắp xếp + phân trang phía client ──────────────────────────
export const PAGE_SIZES = [10, 25, 50, 100];
const isNilValue = (v) => v === null || v === undefined || v === "" || (typeof v === "number" && Number.isNaN(v));
const compareValues = (a, b) => {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), "vi", { numeric: true, sensitivity: "base" });
};

export const useTableView = (rows, accessors, initialSort = null, initialSize = 25) => {
  const [sort, setSort]       = useState(initialSort);   // { key, dir: "asc" | "desc" } | null
  const [pageIdx, setPageIdx] = useState(0);
  const [size, setSizeState]  = useState(initialSize);
  const accRef = useRef(accessors);
  accRef.current = accessors;

  const sorted = useMemo(() => {
    const get = sort && accRef.current[sort.key];
    if (!get) return rows;
    const dir = sort.dir === "desc" ? -1 : 1;
    return [...rows].sort((a, b) => {
      const x = get(a), y = get(b);
      if (isNilValue(x) || isNilValue(y)) return (isNilValue(x) ? 1 : 0) - (isNilValue(y) ? 1 : 0);
      return dir * compareValues(x, y);
    });
  }, [rows, sort]);

  const total     = sorted.length;
  const pageCount = Math.max(1, Math.ceil(total / size));
  const page      = Math.min(pageIdx, pageCount - 1);
  const start     = page * size;
  return {
    rows: sorted.slice(start, start + size),
    total, sort, page, pageCount, size, start,
    toggleSort: (key) => {
      setPageIdx(0);
      setSort(cur => (!cur || cur.key !== key) ? { key, dir: "asc" } : (cur.dir === "asc" ? { key, dir: "desc" } : null));
    },
    goTo: (n) => setPageIdx(Math.max(0, Math.min(n, pageCount - 1))),
    setSize: (n) => { setSizeState(n); setPageIdx(0); },
  };
};

export const SortableHeader = ({ cols, view }) => (
  <thead>
    <tr style={{ background:"var(--surface-subtle)", borderBottom:"1px solid var(--border)" }}>
      {cols.map((c, i) => {
        const col = typeof c === "string" ? { label: c } : c;
        const active = Boolean(col.sort && view.sort && view.sort.key === col.sort);
        const ariaSort = col.sort ? (active ? (view.sort.dir === "asc" ? "ascending" : "descending") : "none") : undefined;
        return (
          <th key={col.label || i} scope="col" aria-sort={ariaSort}
              style={{ padding:"12px 16px", textAlign: col.align || "left", fontSize:12, letterSpacing:0.3, color:"var(--text-secondary)", fontWeight:600, whiteSpace:"nowrap" }}>
            {col.sort ? (
              <button type="button" onClick={() => view.toggleSort(col.sort)} title="Bấm để sắp xếp"
                style={{ background:"none", border:"none", padding:"2px 4px", minHeight:24, font:"inherit", color:"inherit", cursor:"pointer", display:"inline-flex", alignItems:"center", gap:4 }}>
                {col.label}
                <span aria-hidden="true" style={{ fontSize:10, color: active ? "var(--primary)" : "var(--text-muted)" }}>
                  {active ? (view.sort.dir === "asc" ? "▲" : "▼") : "↕"}
                </span>
              </button>
            ) : col.label}
          </th>
        );
      })}
    </tr>
  </thead>
);

export const TablePager = ({ view }) => {
  if (view.total === 0) return null;
  const from = view.start + 1;
  const to = Math.min(view.start + view.size, view.total);
  const pageBtn = (label, target, disabled, aria) => (
    <button type="button" className="btn-ghost" disabled={disabled} aria-label={aria} onClick={() => view.goTo(target)}
      style={{ padding:"4px 10px", minHeight:28, fontSize:12 }}>
      {label}
    </button>
  );
  return (
    <div style={{ display:"flex", flexWrap:"wrap", gap:12, alignItems:"center", justifyContent:"space-between", padding:"12px 16px", borderTop:"1px solid var(--border)", fontSize:12, color:"var(--text-muted)" }}>
      <span aria-live="polite" className="tabular-nums">Hiển thị {from}–{to} / {view.total}</span>
      {view.total > PAGE_SIZES[0] && (
        <div style={{ display:"flex", alignItems:"center", gap:8, flexWrap:"wrap" }}>
          <label style={{ display:"inline-flex", alignItems:"center", gap:6 }}>
            Số dòng
            <select className="glass-input" value={view.size} onChange={e => view.setSize(Number(e.target.value))}
              style={{ width:"auto", minHeight:28, padding:"4px 8px", fontSize:12 }}>
              {PAGE_SIZES.map(n => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          {pageBtn("‹ Trước", view.page - 1, view.page === 0, "Trang trước")}
          <span className="tabular-nums">Trang {view.page + 1} / {view.pageCount}</span>
          {pageBtn("Sau ›", view.page + 1, view.page >= view.pageCount - 1, "Trang sau")}
        </div>
      )}
    </div>
  );
};
