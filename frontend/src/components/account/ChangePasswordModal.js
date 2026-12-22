import { useState } from "react";
import { apiPost } from "../../api/client";
import { passwordError, PASSWORD_HINT } from "../../utils/password";
import { GlassInput, Label, Modal } from "../ui";

// Đổi xong thì server thu hồi token, nên chỉ còn đường đăng nhập lại (onDone).
export const ChangePasswordModal = ({ onClose, onDone }) => {
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const invalid = !form.current ? "Nhập mật khẩu hiện tại"
      : passwordError(form.next) || (form.next !== form.confirm ? "Mật khẩu nhập lại không khớp" : null);
    if (invalid) { setError(invalid); return; }
    setBusy(true);
    setError("");
    try {
      const res = await apiPost("/auth/change-password", { current_password: form.current, new_password: form.next });
      setDone(res.message || "Đã đổi mật khẩu. Vui lòng đăng nhập lại.");
    } catch (err) { setError(err.message || "Đổi mật khẩu thất bại."); }
    setBusy(false);
  };

  return (
    <Modal title="Đổi mật khẩu" onClose={done ? onDone : onClose}>
      {done ? (
        <div style={{ display: "grid", gap: 14 }}>
          <div role="status" style={{ fontSize: 14 }}>{done}</div>
          <div><button type="button" className="btn-primary" onClick={onDone}>Đăng nhập lại</button></div>
        </div>
      ) : (
        <form onSubmit={submit} style={{ display: "grid", gap: 14 }}>
          <div><Label>MẬT KHẨU HIỆN TẠI</Label><GlassInput type="password" autoComplete="current-password" value={form.current} onChange={set("current")} /></div>
          <div><Label>MẬT KHẨU MỚI ({PASSWORD_HINT})</Label><GlassInput type="password" autoComplete="new-password" value={form.next} onChange={set("next")} /></div>
          <div><Label>NHẬP LẠI MẬT KHẨU MỚI</Label><GlassInput type="password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} /></div>
          {error && <div role="alert" style={{ color: "var(--status-danger-fg)", fontSize: 13 }}>{error}</div>}
          <div style={{ display: "flex", gap: 10 }}>
            <button type="submit" className="btn-primary" disabled={busy}>{busy ? "Đang lưu..." : "Đổi mật khẩu"}</button>
            <button type="button" className="btn-ghost" onClick={onClose}>Hủy</button>
          </div>
        </form>
      )}
    </Modal>
  );
};
