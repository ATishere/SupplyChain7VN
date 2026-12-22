import { useState } from "react";
import { request } from "../../api/client";
import { setAuth } from "../../auth/auth";
import { Label, GlassInput, ColdStartBanner } from "../../components/ui";

export const LoginPage = ({ onLogin, onCustomerPortal }) => {
  const [form, setForm] = useState({ username: "", password: "" });
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const handle = async () => {
    if (!form.username || !form.password) {
      setErr("Vui lòng nhập đầy đủ thông tin.");
      return;
    }
    setLoading(true);
    setErr("");
    try {
      const res = await request("/auth/login", "POST", { username: form.username, password: form.password });
      localStorage.setItem("token", res.access_token);
      const auth = setAuth("app", {
        username: form.username,
        role: res.role,
        full_name: res.full_name,
        organization_id: res.organization_id,
        customer_id: res.customer_id,
        organization: res.organization,
      });
      onLogin(auth);
    } catch (e) {
      setErr(e.message || "Đăng nhập thất bại. Vui lòng kiểm tra lại tài khoản.");
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 16, background: "var(--bg)" }}>
      <div className="fade-up" style={{ width: "100%", maxWidth: 400 }}>
        <div style={{ textAlign: "center", marginBottom: 28 }}>
          <div style={{ width: 64, height: 64, margin: "0 auto 14px", background: "linear-gradient(135deg, var(--primary), #FFCD00)", borderRadius: 16, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 30, color: "#FFFFFF" }} aria-hidden="true">⬡</div>
          <h1 style={{ fontFamily: "var(--font-head)", fontSize: 30, fontWeight: 700, letterSpacing: -0.8 }}>
            Supply<span style={{ color: "var(--primary)" }}>Chain7VN</span>
          </h1>
          <div style={{ color: "var(--text-muted)", fontSize: 12, letterSpacing: 2.5, marginTop: 4 }}>QUẢN LÝ CHUỖI CUNG ỨNG</div>
        </div>

        <ColdStartBanner />

        <div className="glass" style={{ padding: 28, position: "relative" }}>
          <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 3, background: "var(--primary)", borderRadius: "12px 12px 0 0" }} />
          <div style={{ marginBottom: 16 }}>
            <Label>TÊN ĐĂNG NHẬP</Label>
            <GlassInput placeholder="admin" value={form.username} onChange={e => setForm({ ...form, username: e.target.value })} />
          </div>
          <div style={{ marginBottom: 20 }}>
            <Label>MẬT KHẨU</Label>
            <GlassInput type="password" placeholder="••••••••" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} onKeyDown={e => e.key === "Enter" && handle()} />
          </div>
          {err && (
            <div role="alert" style={{ background: "var(--status-danger-bg)", border: "1px solid var(--status-danger-border)", borderRadius: 8, padding: "10px 14px", color: "var(--status-danger-fg)", fontSize: 13, marginBottom: 16 }}>
              {err}
            </div>
          )}
          <button type="button" className="btn-primary" onClick={handle} disabled={loading} style={{ width: "100%", padding: "12px", fontSize: 15 }}>
            {loading ? "Đang đăng nhập..." : "Đăng nhập →"}
          </button>

          <div style={{ display: "flex", alignItems: "center", gap: 12, margin: "20px 0 16px" }}>
            <div style={{ flex: 1, height: 1, background: "var(--border)" }} />
            <span style={{ fontSize: 12, color: "var(--text-muted)", letterSpacing: 1 }}>HOẶC</span>
            <div style={{ flex: 1, height: 1, background: "var(--border)" }} />
          </div>

          <button type="button" className="btn-teal" onClick={onCustomerPortal} style={{ width: "100%", padding: "12px", fontSize: 14 }}>
            🛒 Cổng khách hàng →
          </button>
          <div style={{ textAlign: "center", marginTop: 10, color: "var(--text-muted)", fontSize: 12 }}>
            Nhập mã khách hàng (VD: C001)
          </div>
        </div>
      </div>
    </div>
  );
};
