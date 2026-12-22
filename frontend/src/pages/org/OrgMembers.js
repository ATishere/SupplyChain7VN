import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost, apiPut } from "../../api/client";
import { useTableView } from "../../utils/tableView";
import { PASSWORD_HINT } from "../../utils/password";
import { ROLE_VI } from "../../utils/format";
import { GlassInput, GlassSelect, Label, IdBadge, StatusBadge, Modal, showToast } from "../../components/ui";
import { DataTable } from "../../components/data/DataTable";
import { PageHeader } from "../../components/layout/PageHeader";

export const OrgMembers = ({ role }) => {
  const canManage = role === "org_manager";
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState("");
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    apiFetch("/organizations/members")
      .then(d => { setData(d); setLoading(false); })
      .catch(e => {
        const msg = e.message || "Không tải được danh sách thành viên.";
        setError(msg);
        showToast(msg, "error");
        setLoading(false);
      });
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async () => {
    setSaving(true);
    try {
      if (modal === "add") {
        await apiPost("/organizations/members", form);
        showToast("Đã thêm thành viên vào tổ chức.");
      } else {
        const payload = { FullName: form.FullName, Position: form.Position, Email: form.Email, Status: form.Status };
        if (form.Password) payload.Password = form.Password;
        await apiPut(`/organizations/members/${form.Username}`, payload);
        showToast("Đã cập nhật thành viên.");
      }
      setModal(null);
      load();
    } catch (e) { showToast(e.message || "Lưu thành viên thất bại.", "error"); }
    setSaving(false);
  };

  const q = search.trim().toLowerCase();
  const filtered = data.filter(m =>
    !q ||
    String(m.Username || "").toLowerCase().includes(q) ||
    String(m.FullName || "").toLowerCase().includes(q) ||
    String(m.Email || "").toLowerCase().includes(q)
  );

  const tv = useTableView(filtered, {
    user: r => r.Username,
    name: r => r.FullName,
    pos: r => r.Position,
    role: r => ROLE_VI[r.Role] || r.Role,
    email: r => r.Email,
    status: r => r.Status || "Active",
  });

  const cols = [
    { label: "Tên đăng nhập", sort: "user" },
    { label: "Họ tên", sort: "name" },
    { label: "Chức vụ", sort: "pos" },
    { label: "Vai trò", sort: "role" },
    { label: "Email", sort: "email" },
    { label: "Trạng thái", sort: "status" },
    { label: "Thao tác" },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        crumb="THÀNH VIÊN"
        title="Quản lý thành viên doanh nghiệp"
        sub={`${data.length} tài khoản thuộc tổ chức`}
        action={canManage ? (
          <button type="button" className="btn-primary" onClick={() => { setForm({ Username: "", Password: "", FullName: "", Position: "", Email: "" }); setModal("add"); }}>
            + Thêm thành viên
          </button>
        ) : null}
      />

      <DataTable
        cols={cols}
        view={tv}
        loading={loading}
        error={error}
        onRetry={load}
        toolbar={
          <div style={{ flex: "1 1 260px", maxWidth: 360 }}>
            <GlassInput aria-label="Tìm thành viên" placeholder="🔍 Tìm theo tên đăng nhập, họ tên, email..." value={search} onChange={e => setSearch(e.target.value)} />
          </div>
        }
        emptyProps={{
          icon: "👥",
          title: "Chưa có thành viên",
          sub: q ? "Không tìm thấy thành viên phù hợp." : "Thêm tài khoản nhân viên mua hàng cho doanh nghiệp.",
        }}
        renderRow={m => (
          <tr key={m.Username} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><IdBadge id={m.Username} /></td>
            <td style={{ padding: "12px 16px", fontWeight: 600, whiteSpace: "nowrap" }}>{m.FullName || "—"}</td>
            <td style={{ padding: "12px 16px", color: "var(--text-muted)", whiteSpace: "nowrap" }}>{m.Position || "—"}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>{ROLE_VI[m.Role] || m.Role}</td>
            <td style={{ padding: "12px 16px", color: "var(--text-muted)", whiteSpace: "nowrap" }}>{m.Email || "—"}</td>
            <td style={{ padding: "12px 16px" }}><StatusBadge status={m.Status === "Inactive" ? "Inactive" : "Active"} /></td>
            <td style={{ padding: "12px 16px" }}>
              {canManage && m.Role !== "admin" ? (
                <button type="button" className="btn-ghost" style={{ fontSize: 12, padding: "5px 12px" }}
                  onClick={() => { setForm({ Username: m.Username, FullName: m.FullName || "", Position: m.Position || "", Email: m.Email || "", Status: m.Status || "Active", Password: "" }); setModal("edit"); }}>
                  Sửa
                </button>
              ) : <span style={{ color: "var(--text-muted)", fontSize: 12 }}>Chỉ xem</span>}
            </td>
          </tr>
        )}
      />

      {modal && (
        <Modal title={modal === "add" ? "Thêm thành viên" : `Sửa thành viên · ${form.Username}`} onClose={() => setModal(null)}>
          <div style={{ display: "grid", gap: 14 }}>
            {modal === "add" && (
              <div><Label>TÊN ĐĂNG NHẬP *</Label><GlassInput value={form.Username || ""} onChange={e => setForm({ ...form, Username: e.target.value })} placeholder="vd: chi.le" /></div>
            )}
            <div><Label>HỌ TÊN *</Label><GlassInput value={form.FullName || ""} onChange={e => setForm({ ...form, FullName: e.target.value })} /></div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <div><Label>CHỨC VỤ</Label><GlassInput value={form.Position || ""} onChange={e => setForm({ ...form, Position: e.target.value })} /></div>
              <div><Label>EMAIL</Label><GlassInput value={form.Email || ""} onChange={e => setForm({ ...form, Email: e.target.value })} /></div>
            </div>
            <div>
              <Label>{modal === "add" ? `MẬT KHẨU * (${PASSWORD_HINT})` : "MẬT KHẨU MỚI (để trống nếu giữ nguyên)"}</Label>
              <GlassInput type="password" value={form.Password || ""} onChange={e => setForm({ ...form, Password: e.target.value })} />
            </div>
            {modal === "edit" && (
              <div>
                <Label>TRẠNG THÁI</Label>
                <GlassSelect value={form.Status || "Active"} onChange={e => setForm({ ...form, Status: e.target.value })}>
                  <option value="Active">Hoạt động</option>
                  <option value="Inactive">Ngừng hoạt động</option>
                </GlassSelect>
              </div>
            )}
            <div style={{ display: "flex", gap: 10, marginTop: 4 }}>
              <button type="button" className="btn-primary" onClick={save} disabled={saving}>{saving ? "Đang lưu..." : "Lưu"}</button>
              <button type="button" className="btn-ghost" onClick={() => setModal(null)}>Hủy</button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
};
