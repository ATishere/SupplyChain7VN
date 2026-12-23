import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPut } from "../../api/client";
import { ROLE_VI } from "../../utils/format";
import {
  GlassCard, GlassInput, Label, ProfileRow, StatusBadge,
  Modal, EmptyState, SkeletonCard, showToast,
} from "../../components/ui";
import { PageHeader } from "../../components/layout/PageHeader";

export const OrgProfile = ({ role }) => {
  const canEdit = role === "org_manager";
  const [org, setOrg] = useState(null);
  const [members, setMembers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([apiFetch("/organizations/me"), apiFetch("/organizations/members")])
      .then(([o, m]) => {
        setOrg(o);
        setMembers(m);
        setForm({
          Address: o.Address || "",
          Representative: o.Representative || "",
          RepresentativePhone: o.RepresentativePhone || "",
          RepresentativeEmail: o.RepresentativeEmail || "",
        });
        setLoading(false);
      })
      .catch(e => { showToast(e.message || "Không tải được hồ sơ doanh nghiệp.", "error"); setLoading(false); });
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async () => {
    setSaving(true);
    try {
      await apiPut(`/organizations/${org.OrganizationID}`, form);
      showToast("Đã cập nhật hồ sơ doanh nghiệp.");
      setEditing(false);
      load();
    } catch (e) { showToast(e.message || "Cập nhật hồ sơ thất bại.", "error"); }
    setSaving(false);
  };

  if (loading) {
    return (
      <div className="fade-up">
        <SkeletonCard h={84} />
        <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: 16, marginTop: 16 }}>
          <SkeletonCard h={300} />
          <SkeletonCard h={300} />
        </div>
      </div>
    );
  }

  if (!org) return <EmptyState icon="🏢" title="Không có hồ sơ doanh nghiệp" sub="Liên hệ quản trị viên để được gán vào tổ chức." />;

  return (
    <div className="fade-up">
      <PageHeader
        crumb="HỒ SƠ DOANH NGHIỆP"
        title={org.OrganizationName}
        sub={`${org.OrganizationID} · ${org.OrganizationCode || ""} · MST ${org.TaxCode || "—"} · Mã KH ${org.CustomerID || "—"}`}
        action={canEdit ? <button type="button" className="btn-primary" onClick={() => setEditing(true)}>Sửa hồ sơ</button> : null}
      />

      <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: 16, marginBottom: 16 }}>
        <GlassCard style={{ padding: 22 }}>
          <div style={{ fontWeight: 600, fontSize: 15, marginBottom: 16 }}>Thông tin pháp lý</div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
            <ProfileRow label="TÊN DOANH NGHIỆP" value={org.OrganizationName} />
            <ProfileRow label="MÃ SỐ THUẾ" value={org.TaxCode} />
            <ProfileRow label="MÃ TỔ CHỨC" value={org.OrganizationCode || org.OrganizationID} />
            <ProfileRow label="MÃ KHÁCH HÀNG" value={org.CustomerID} />
            <ProfileRow label="NGƯỜI ĐẠI DIỆN" value={org.Representative} />
            <ProfileRow label="ĐIỆN THOẠI" value={org.RepresentativePhone} />
            <ProfileRow label="EMAIL" value={org.RepresentativeEmail} />
            <ProfileRow label="TRẠNG THÁI" value={org.Status === "Inactive" ? "Ngừng hoạt động" : "Hoạt động"} />
            <div style={{ gridColumn: "1 / -1" }}><ProfileRow label="ĐỊA CHỈ" value={org.Address} /></div>
          </div>
        </GlassCard>

        <GlassCard style={{ padding: 22 }}>
          <div style={{ fontWeight: 600, fontSize: 15, marginBottom: 16 }}>Thành viên ({members.length})</div>
          {members.map(m => (
            <div key={m.Username} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "10px 0", borderBottom: "1px solid var(--border)" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600 }}>{m.FullName || m.Username}</div>
                <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>{m.Position || ROLE_VI[m.Role] || m.Role} · {m.Username}</div>
              </div>
              <StatusBadge status={m.Status === "Inactive" ? "Inactive" : "Active"} />
            </div>
          ))}
          {members.length === 0 && <div style={{ fontSize: 13, color: "var(--text-muted)" }}>Chưa có thành viên.</div>}
        </GlassCard>
      </div>

      {editing && (
        <Modal title="Sửa hồ sơ doanh nghiệp" onClose={() => setEditing(false)}>
          <div style={{ display: "grid", gap: 14 }}>
            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
              Chỉ các trường liên hệ được sửa. Tên doanh nghiệp và mã số thuế do quản trị viên hệ thống quản lý.
            </div>
            <div><Label>ĐỊA CHỈ</Label><GlassInput value={form.Address || ""} onChange={e => setForm({ ...form, Address: e.target.value })} /></div>
            <div><Label>NGƯỜI ĐẠI DIỆN</Label><GlassInput value={form.Representative || ""} onChange={e => setForm({ ...form, Representative: e.target.value })} /></div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <div><Label>ĐIỆN THOẠI</Label><GlassInput value={form.RepresentativePhone || ""} onChange={e => setForm({ ...form, RepresentativePhone: e.target.value })} /></div>
              <div><Label>EMAIL</Label><GlassInput value={form.RepresentativeEmail || ""} onChange={e => setForm({ ...form, RepresentativeEmail: e.target.value })} /></div>
            </div>
            <div style={{ display: "flex", gap: 10, marginTop: 4 }}>
              <button type="button" className="btn-primary" onClick={save} disabled={saving}>{saving ? "Đang lưu..." : "Lưu thay đổi"}</button>
              <button type="button" className="btn-ghost" onClick={() => setEditing(false)}>Hủy</button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
};
