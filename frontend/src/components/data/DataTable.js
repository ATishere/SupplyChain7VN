import { GlassCard, EmptyState, SkeletonRow } from "../ui";
import { SortableHeader, TablePager } from "../../utils/tableView";

export const DataTable = ({
  cols,
  view,
  loading = false,
  error = null,
  onRetry,
  emptyProps,
  toolbar,
  renderRow,
}) => (
  <GlassCard style={{ padding: 0, overflow: "hidden" }}>
    {toolbar && (
      <div style={{ padding: "14px 16px", borderBottom: "1px solid var(--border)", display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
        {toolbar}
      </div>
    )}
    {error ? (
      <div style={{ padding: "32px 20px", textAlign: "center", color: "var(--status-danger-fg)" }}>
        <div style={{ fontWeight: 600, marginBottom: 8 }}>{error}</div>
        {onRetry && <button type="button" className="btn-ghost" onClick={onRetry}>Thử lại</button>}
      </div>
    ) : loading ? (
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <SortableHeader cols={cols} view={view} />
          <tbody>
            {[1, 2, 3, 4, 5].map(i => <SkeletonRow key={i} />)}
          </tbody>
        </table>
      </div>
    ) : view.total === 0 ? (
      <EmptyState {...(emptyProps || {})} />
    ) : (
      <>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <SortableHeader cols={cols} view={view} />
            <tbody>{view.rows.map(renderRow)}</tbody>
          </table>
        </div>
        <TablePager view={view} />
      </>
    )}
  </GlassCard>
);
