import { useState, useEffect, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { apiFetch, apiPost, apiPut } from "../../api/client";
import { useTableView } from "../../utils/tableView";
import { ROLE_VI } from "../../utils/format";
import { passwordError, PASSWORD_HINT } from "../../utils/password";
import { GlassInput, GlassSelect, Label, IdBadge, StatusBadge, Modal, askConfirm, showToast } from "../../components/ui";
import { DataTable } from "../../components/data/DataTable";
import { PageHeader } from "../../components/layout/PageHeader";

const ROLES = ["admin", "org_manager", "org_staff", "customer", "supplier"];
const BLANK = { Username: "", Password: "", FullName: "", Role: "org_manager", CustomerID: "", SupplierID: "", Position: "", Email: "" };

// Khách hàng có thể gắn với vai trò: org_* cần Business; customer cần Individual chưa có tài khoản.
export const eligibleCustomers = (customers, users, role) => {
  if (role === "admin" || role === "supplier") return [];
  if (role !== "customer") return customers.filter(c => c.CustomerType === "Business");
  const taken = new Set(users.filter(u => u.Role === "customer").map(u => u.CustomerID));
  return customers.filter(c => c.CustomerType !== "Business" && !taken.has(c.CustomerID));
};

export const Accounts = ({ username }) => {
  const [params, setParams] = useSearchParams();
  const linkedCustomer = params.get("customer") || "";
  const [users, setUsers] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [modal, setModal] = useState(null);   // "add" | "edit" | "password"
  const [form, setForm] = useState(BLANK);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([apiFetch("/admin/users"), apiFetch("/customers"), apiFetch("/suppliers")])
      .then(([u, c, s]) => { setUsers(u); setCustomers(c); setSuppliers(s); setLoading(false); })
      .catch(e => { setError(e.message || "Không tải được danh sách tài khoản."); setLoading(false); });
  }, []);
  useEffect(() => { load(); }, [load]);

  // Mở sẵn form khi bấm "Cấp tài khoản" ở màn hình Khách hàng / Tổ chức
  useEffect(() => {
    if (!linkedCustomer || loading) return;
    const c = customers.find(x => x.CustomerID === linkedCustomer);
    if (c) {
      const role = c.CustomerType === "Business" ? "org_manager" : "customer";
      if (role === "customer" && users.some(u => u.Role === "customer" && u.CustomerID === c.CustomerID)) {
        showToast("Khách hàng này đã có tài khoản.", "error");
        setSearch(c.CustomerID);
      } else {
        setForm({ ...BLANK, Role: role, CustomerID: c.CustomerID, FullName: c.CustomerName || "" });
        setModal("add");
      }
    }
    setParams({}, { replace: true });
  }, [linkedCustomer, loading, customers, users, setParams]);

  const isSelf = (u) => String(u.Username).toLowerCase() === String(username || "").toLowerCase();

  const save = async () => {
    if (modal !== "edit") {
      const invalid = passwordError(form.Password);
      if (invalid) { showToast(invalid, "error"); return; }
    }
    if (modal === "add") {
      if (!form.Username.trim() || !form.FullName.trim()) { showToast("Nhập tên đăng nhập và họ tên.", "error"); return; }
      if (form.Role === "supplier" && !form.SupplierID) { showToast("Chọn nhà cung cấp cho tài khoản.", "error"); return; }
      if (!["admin", "supplier"].includes(form.Role) && !form.CustomerID) { showToast("Chọn khách hàng hoặc tổ chức cho tài khoản.", "error"); return; }
    }
    setSaving(true);
    try {
      if (modal === "add") {
        const payload = { ...form, Username: form.Username.trim() };
        if (["admin", "supplier"].includes(payload.Role)) delete payload.CustomerID;
        if (payload.Role !== "supplier") delete payload.SupplierID;
        Object.keys(payload).forEach(k => { if (payload[k] === "") delete payload[k]; });
        await apiPost("/admin/users", payload);
        showToast(`Đã tạo tài khoản ${payload.Username}.`);
      } else if (modal === "edit") {
        await apiPut(`/admin/users/${form.Username}`, { FullName: form.FullName, Position: form.Position, Email: form.Email });
        showToast("Đã cập nhật tài khoản.");
      } else {
        await apiPut(`/admin/users/${form.Username}`, { Password: form.Password });
        showToast(`Đã đặt lại mật khẩu cho ${form.Username}.`);
      }
      setModal(null);
      load();
    } catch (e) { showToast(e.message || "Lưu tài khoản thất bại.", "error"); }
    setSaving(false);
  };

  const toggleStatus = async (u) => {
    const lock = u.Status === "Active";
    if (!await askConfirm(lock ? `Khóa tài khoản ${u.Username}? Phiên đang đăng nhập sẽ mất hiệu lực.` : `Mở lại tài khoản ${u.Username}?`, { danger: lock })) return;
    try {
      await apiPut(`/admin/users/${u.Username}`, { Status: lock ? "Inactive" : "Active" });
      showToast(lock ? `Đã khóa ${u.Username}.` : `Đã mở ${u.Username}.`);
      load();
    } catch (e) { showToast(e.message || "Đổi trạng thái thất bại.", "error"); }
  };

  const q = search.trim().toLowerCase();
  const filtered = users.filter(u => (!roleFilter || u.Role === roleFilter) &&
    (!q || [u.Username, u.FullName, u.CustomerID, u.CustomerName, u.SupplierID, u.SupplierName].some(v => String(v || "").toLowerCase().includes(q))));
  const tv = useTableView(filtered, {
    user: r => r.Username, name: r => r.FullName, role: r => ROLE_VI[r.Role] || r.Role,
    cust: r => r.CustomerName || r.SupplierName || "", status: r => r.Status,
  });
  const activeAdmins = users.filter(u => u.Role === "admin" && u.Status === "Active").length;
  const options = eligibleCustomers(customers, users, form.Role);
  const small = { fontSize: 12, padding: "5px 12px" };
  const openAdd = () => { setForm(BLANK); setModal("add"); };

  return (
    <div className="fade-up">
      <PageHeader crumb="HỆ THỐNG" title="Tài khoản" sub={`${users.length} tài khoản`}
        action={<button type="button" className="btn-primary" onClick={openAdd}>+ Tạo tài khoản</button>} />

      {!loading && !error && activeAdmins < 2 && (
        <div role="alert" style={{ background: "var(--status-warning-bg)", border: "1px solid var(--status-warning-border)", color: "var(--status-warning-fg)", borderRadius: 8, padding: "10px 14px", marginBottom: 16, fontSize: 13 }}>
          Chỉ có {activeAdmins} quản trị viên đang hoạt động. Người lập chứng từ không được tự duyệt, hãy tạo thêm quản trị viên thứ hai.
        </div>
      )}

      <DataTable
        cols={[{ label: "Tên đăng nhập", sort: "user" }, { label: "Họ tên", sort: "name" }, { label: "Vai trò", sort: "role" },
          { label: "Đơn vị", sort: "cust" }, { label: "Trạng thái", sort: "status" }, { label: "Thao tác" }]}
        view={tv} loading={loading} error={error} onRetry={load}
        toolbar={
          <>
            <div style={{ flex: "1 1 260px" }}>
              <GlassInput aria-label="Tìm tài khoản" placeholder="Tìm theo tên đăng nhập, họ tên, mã đơn vị..." value={search} onChange={e => setSearch(e.target.value)} />
            </div>
            <div style={{ flex: "0 0 210px" }}>
              <GlassSelect aria-label="Lọc theo vai trò" value={roleFilter} onChange={e => setRoleFilter(e.target.value)}>
                <option value="">— Tất cả vai trò —</option>
                {ROLES.map(r => <option key={r} value={r}>{ROLE_VI[r]}</option>)}
              </GlassSelect>
            </div>
          </>
        }
        emptyProps={{ icon: "👤", title: "Không có tài khoản phù hợp" }}
        renderRow={u => (
          <tr key={u.Username} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><IdBadge id={u.Username} /></td>
            <td style={{ padding: "12px 16px", fontWeight: 600 }}>{u.FullName || "—"}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>{ROLE_VI[u.Role] || u.Role}</td>
            <td style={{ padding: "12px 16px", color: "var(--text-muted)" }}>{u.CustomerID ? `${u.CustomerID} · ${u.CustomerName}` : u.SupplierID ? `${u.SupplierID} · ${u.SupplierName}` : "—"}</td>
            <td style={{ padding: "12px 16px" }}><StatusBadge status={u.Status} /></td>
            <td style={{ padding: "12px 16px" }}>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                <button type="button" className="btn-ghost" style={small}
                  onClick={() => { setForm({ Username: u.Username, FullName: u.FullName || "", Position: u.Position || "", Email: u.Email || "" }); setModal("edit"); }}>Sửa</button>
                {u.Role !== "admin" && !isSelf(u) && (
                  <button type="button" className="btn-ghost" style={small}
                    onClick={() => { setForm({ Username: u.Username, Password: "" }); setModal("password"); }}>Đặt lại mật khẩu</button>
                )}
                {isSelf(u) ? <span style={{ fontSize: 12, color: "var(--text-muted)" }}>Tài khoản của bạn</span> : (
                  <button type="button" className={u.Status === "Active" ? "btn-danger" : "btn-teal"} style={small} onClick={() => toggleStatus(u)}>
                    {u.Status === "Active" ? "Khóa" : "Mở khóa"}
                  </button>
                )}
              </div>
            </td>
          </tr>
        )}
      />

      {modal && (
        <Modal title={modal === "add" ? "Tạo tài khoản" : modal === "edit" ? `Sửa tài khoản · ${form.Username}` : `Đặt lại mật khẩu · ${form.Username}`} onClose={() => setModal(null)}>
          <div style={{ display: "grid", gap: 14 }}>
            {modal === "add" && (
              <>
                <div><Label>VAI TRÒ</Label>
                  <GlassSelect value={form.Role} onChange={e => setForm({ ...form, Role: e.target.value, CustomerID: "", SupplierID: "" })} style={{ width: "100%" }}>
                    {ROLES.map(r => <option key={r} value={r}>{ROLE_VI[r]}</option>)}
                  </GlassSelect>
                </div>
                {form.Role === "supplier" && (
                  <div><Label>NHÀ CUNG CẤP *</Label>
                    <GlassSelect aria-label="Nhà cung cấp" value={form.SupplierID} onChange={e => setForm({ ...form, SupplierID: e.target.value })} style={{ width: "100%" }}>
                      <option value="">— Chọn —</option>
                      {suppliers.map(s => <option key={s.SupplierID} value={s.SupplierID}>{s.SupplierID} · {s.SupplierName}</option>)}
                    </GlassSelect>
                  </div>
                )}
                {!["admin", "supplier"].includes(form.Role) && (
                  <div><Label>{form.Role === "customer" ? "KHÁCH LẺ *" : "TỔ CHỨC *"}</Label>
                    <GlassSelect value={form.CustomerID} onChange={e => setForm({ ...form, CustomerID: e.target.value })} style={{ width: "100%" }}>
                      <option value="">— Chọn —</option>
                      {options.map(c => <option key={c.CustomerID} value={c.CustomerID}>{c.CustomerID} · {c.CustomerName}</option>)}
                    </GlassSelect>
                  </div>
                )}
                {form.Role === "customer" && (
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Khách lẻ đăng nhập ở Cổng khách hàng bằng mã khách hàng và mật khẩu này.</div>
                )}
                <div><Label>TÊN ĐĂNG NHẬP * (chữ, số, . _ -)</Label><GlassInput autoComplete="off" value={form.Username} onChange={e => setForm({ ...form, Username: e.target.value })} /></div>
              </>
            )}
            {modal !== "password" && (
              <>
                <div><Label>HỌ TÊN *</Label><GlassInput value={form.FullName} onChange={e => setForm({ ...form, FullName: e.target.value })} /></div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  <div><Label>CHỨC VỤ</Label><GlassInput value={form.Position} onChange={e => setForm({ ...form, Position: e.target.value })} /></div>
                  <div><Label>EMAIL</Label><GlassInput type="email" value={form.Email} onChange={e => setForm({ ...form, Email: e.target.value })} /></div>
                </div>
              </>
            )}
            {modal !== "edit" && (
              <div><Label>{modal === "add" ? "MẬT KHẨU" : "MẬT KHẨU MỚI"} * ({PASSWORD_HINT})</Label>
                <GlassInput type="password" autoComplete="new-password" value={form.Password} onChange={e => setForm({ ...form, Password: e.target.value })} />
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
