import { useState, useEffect } from "react";
import { useTheme } from "../../theme/ThemeContext";

const LANDING_TARGETS = { suppliers: 6, products: 6, orders: 20, warehouses: 4 };

export const LandingPage = ({ onEnter }) => {
  const { theme, toggleTheme } = useTheme();
  const [count, setCount] = useState({ suppliers: 0, products: 0, orders: 0, warehouses: 0 });

  useEffect(() => {
    const duration = 1200;
    const steps = 40;
    const interval = duration / steps;
    let step = 0;
    const timer = setInterval(() => {
      step++;
      const progress = step / steps;
      const ease = 1 - Math.pow(1 - progress, 3);
      setCount({
        suppliers:  Math.floor(LANDING_TARGETS.suppliers  * ease),
        products:   Math.floor(LANDING_TARGETS.products   * ease),
        orders:     Math.floor(LANDING_TARGETS.orders     * ease),
        warehouses: Math.floor(LANDING_TARGETS.warehouses * ease),
      });
      if (step >= steps) clearInterval(timer);
    }, interval);
    return () => clearInterval(timer);
  }, []);

  const features = [
    { icon: "🏭", title: "Quản lý nhà cung cấp", desc: "Theo dõi toàn bộ nhà cung cấp trong một nơi — liên hệ, địa điểm và mối quan hệ sản phẩm." },
    { icon: "📦", title: "Danh mục sản phẩm", desc: "Duy trì danh mục sản phẩm phong phú với phân loại, giá bán và liên kết nhà cung cấp." },
    { icon: "🏗", title: "Quản lý kho hàng", desc: "Giám sát sức chứa, công suất và mức tồn kho trên nhiều địa điểm khác nhau." },
    { icon: "📋", title: "Theo dõi tồn kho & sổ kho", desc: "Theo dõi tồn kho theo thời gian thực với cảnh báo sắp hết, kiểm kê và sổ kho." },
    { icon: "🏢", title: "Cổng B2B Tổ chức", desc: "Doanh nghiệp khách hàng xem danh mục, tạo yêu cầu mua (CPR) và quản lý thành viên." },
    { icon: "🛒", title: "Quy trình Mua & Bán khép kín", desc: "Từ PR → PO → Nhập kho (GRN) đến CPR → Đơn hàng → Hóa đơn → Trả hàng." },
  ];

  const steps = [
    { num: "01", title: "Thêm nhà cung cấp & sản phẩm", desc: "Kết nối nhà cung cấp và xây dựng danh mục sản phẩm với phân loại và giá bán." },
    { num: "02", title: "Thiết lập kho hàng & tồn kho", desc: "Tạo kho hàng và gán tồn kho để theo dõi công suất theo thời gian thực." },
    { num: "03", title: "Đăng ký tổ chức & khách hàng", desc: "Quản lý doanh nghiệp đối tác, tài khoản thành viên và hạn mức mua hàng." },
    { num: "04", title: "Vận hành mua bán & kiểm kê", desc: "Duyệt chứng từ theo vai trò và theo dõi KPI trực tiếp trên bảng tổng quan." },
  ];

  return (
    <div style={{ minHeight: "100vh", position: "relative", zIndex: 1, overflowX: "hidden", background: "var(--bg)", color: "var(--text)" }}>
      <nav className="land-nav" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "16px 48px", position: "sticky", top: 0, zIndex: 100, background: "var(--surface)", borderBottom: "1px solid var(--border)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 40, height: 40, background: "linear-gradient(135deg, var(--primary), #FFCD00)", borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20, color: "#FFFFFF" }} aria-hidden="true">⬡</div>
          <div style={{ fontFamily: "var(--font-head)", fontSize: 20, fontWeight: 700, letterSpacing: -0.5 }}>
            Supply<span style={{ color: "var(--primary)" }}>Chain7VN</span>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span className="land-tag" style={{ fontSize: 11, color: "var(--text-muted)", letterSpacing: 1.8, fontWeight: 600 }}>QUẢN LÝ CHUỖI CUNG ỨNG</span>
          <button type="button" className="btn-ghost" onClick={toggleTheme} aria-label={theme === "dark" ? "Chuyển giao diện sáng" : "Chuyển giao diện tối"} style={{ padding: "6px 10px" }}>
            {theme === "dark" ? "☀️" : "🌙"}
          </button>
          <button type="button" className="btn-primary" onClick={onEnter} style={{ padding: "10px 22px", fontSize: 14 }}>Đăng nhập →</button>
        </div>
      </nav>

      <section style={{ textAlign: "center", padding: "88px 24px 64px", maxWidth: 920, margin: "0 auto" }} className="fade-up">
        <div style={{ display: "inline-flex", alignItems: "center", gap: 8, background: "var(--primary-soft)", border: "1px solid var(--primary-soft-border)", borderRadius: 999, padding: "6px 18px", marginBottom: 28, fontSize: 12, color: "var(--primary-soft-text)", letterSpacing: 1.2, fontWeight: 600 }}>
          <span className="blink" aria-hidden="true">●</span>
          HỆ THỐNG QUẢN LÝ CHUỖI CUNG ỨNG B2B
        </div>
        <h1 style={{ fontFamily: "var(--font-head)", fontSize: "clamp(36px, 6vw, 64px)", fontWeight: 700, lineHeight: 1.1, letterSpacing: -1.5, marginBottom: 22 }}>
          Quản lý chuỗi cung ứng
          <span style={{ display: "block", color: "var(--primary)" }}>thông minh</span>
          cho doanh nghiệp Việt Nam.
        </h1>
        <p style={{ fontSize: 17, color: "var(--text-secondary)", maxWidth: 600, margin: "0 auto 36px", lineHeight: 1.65 }}>
          SupplyChain7VN thống nhất toàn bộ quy trình nhà cung cấp, sản phẩm, kho hàng, tồn kho, mua hàng, bán hàng và cổng doanh nghiệp B2B trong một nền tảng duy nhất.
        </p>
        <div style={{ display: "flex", gap: 12, justifyContent: "center", flexWrap: "wrap" }}>
          <button type="button" className="btn-primary" onClick={onEnter} style={{ padding: "12px 28px", fontSize: 15 }}>Bắt đầu ngay →</button>
          <button type="button" className="btn-ghost" style={{ padding: "12px 24px", fontSize: 14 }} onClick={() => document.getElementById("features-section")?.scrollIntoView({ behavior: "smooth" })}>
            Khám phá tính năng
          </button>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 1, marginTop: 56, background: "var(--border)", borderRadius: 12, border: "1px solid var(--border)", overflow: "hidden", boxShadow: "var(--shadow-sm)" }}>
          {[
            { label: "Nhà cung cấp", val: count.suppliers, suffix: "+", sub: "Đã đăng ký", icon: "🏭" },
            { label: "Sản phẩm", val: count.products, suffix: "+", sub: "Trong danh mục", icon: "📦" },
            { label: "Đơn hàng", val: count.orders, suffix: "+", sub: "Đã xử lý", icon: "🛒" },
            { label: "Kho hàng", val: count.warehouses, suffix: "+", sub: "Địa điểm", icon: "🏗" },
          ].map((s) => (
            <div key={s.label} style={{ padding: "24px 16px", textAlign: "center", background: "var(--surface)" }}>
              <div style={{ fontSize: 22, marginBottom: 8 }} aria-hidden="true">{s.icon}</div>
              <div className="tabular-nums" style={{ fontFamily: "var(--font-head)", fontSize: 36, fontWeight: 700, color: "var(--text)", lineHeight: 1 }}>{s.val}{s.suffix}</div>
              <div style={{ fontSize: 13, fontWeight: 600, marginTop: 8 }}>{s.label}</div>
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>{s.sub}</div>
            </div>
          ))}
        </div>
      </section>

      <section id="features-section" style={{ padding: "64px 24px", maxWidth: 1160, margin: "0 auto" }}>
        <div style={{ textAlign: "center", marginBottom: 44 }}>
          <div style={{ fontSize: 11, color: "var(--primary-soft-text)", letterSpacing: 2.5, fontWeight: 700, marginBottom: 10 }}>TẤT CẢ NHỮNG GÌ BẠN CẦN</div>
          <h2 style={{ fontFamily: "var(--font-head)", fontSize: "clamp(24px,3.5vw,38px)", fontWeight: 700 }}>Được xây dựng cho chuỗi cung ứng hiện đại</h2>
          <p style={{ color: "var(--text-muted)", marginTop: 10, fontSize: 15, maxWidth: 520, margin: "10px auto 0" }}>
            Sáu mô-đun cốt lõi bao phủ mọi mắt xích từ mua hàng đến giao nhận và kiểm kê.
          </p>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 18 }}>
          {features.map((f) => (
            <div key={f.title} className="glass card-3d" style={{ padding: 24, position: "relative", overflow: "hidden" }}>
              <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 3, background: "var(--primary)" }} />
              <div style={{ width: 44, height: 44, borderRadius: 10, background: "var(--primary-soft)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 22, marginBottom: 14 }} aria-hidden="true">{f.icon}</div>
              <div style={{ fontFamily: "var(--font-head)", fontSize: 16, fontWeight: 600, marginBottom: 8 }}>{f.title}</div>
              <div style={{ fontSize: 13, color: "var(--text-muted)", lineHeight: 1.6 }}>{f.desc}</div>
            </div>
          ))}
        </div>
      </section>

      <section style={{ padding: "56px 24px", maxWidth: 1120, margin: "0 auto" }}>
        <div style={{ textAlign: "center", marginBottom: 40 }}>
          <div style={{ fontSize: 11, color: "var(--primary-soft-text)", letterSpacing: 2.5, fontWeight: 700, marginBottom: 10 }}>QUY TRÌNH ĐƠN GIẢN</div>
          <h2 style={{ fontFamily: "var(--font-head)", fontSize: "clamp(24px,3.5vw,38px)", fontWeight: 700 }}>Bắt đầu trong vài phút</h2>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 16 }}>
          {steps.map((s) => (
            <div key={s.num} className="glass" style={{ padding: 22, textAlign: "center" }}>
              <div className="tabular-nums" style={{ width: 46, height: 46, margin: "0 auto 14px", borderRadius: "50%", background: "var(--primary-soft)", border: "1px solid var(--primary-soft-border)", color: "var(--primary-soft-text)", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: "var(--font-head)", fontSize: 14, fontWeight: 700 }}>{s.num}</div>
              <div style={{ fontFamily: "var(--font-head)", fontSize: 15, fontWeight: 600, marginBottom: 8 }}>{s.title}</div>
              <div style={{ fontSize: 12, color: "var(--text-muted)", lineHeight: 1.6 }}>{s.desc}</div>
            </div>
          ))}
        </div>
      </section>

      <section style={{ padding: "48px 24px 80px", maxWidth: 880, margin: "0 auto", textAlign: "center" }}>
        <div className="glass" style={{ padding: "48px 32px", position: "relative", overflow: "hidden" }}>
          <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 4, background: "var(--primary)" }} />
          <h2 style={{ fontFamily: "var(--font-head)", fontSize: "clamp(22px,3.5vw,34px)", fontWeight: 700, marginBottom: 12 }}>Sẵn sàng quản lý chuỗi cung ứng?</h2>
          <p style={{ color: "var(--text-muted)", fontSize: 15, maxWidth: 460, margin: "0 auto 28px" }}>Đăng nhập để trải nghiệm hệ thống quản lý chuỗi cung ứng B2B toàn diện.</p>
          <button type="button" className="btn-primary" onClick={onEnter} style={{ padding: "12px 32px", fontSize: 15 }}>Vào bảng tổng quan →</button>
        </div>
      </section>

      <footer style={{ borderTop: "1px solid var(--border)", padding: "24px 48px", display: "flex", flexWrap: "wrap", gap: 12, justifyContent: "space-between", alignItems: "center", color: "var(--text-muted)", fontSize: 12, background: "var(--surface)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div style={{ width: 26, height: 26, background: "linear-gradient(135deg, var(--primary), #FFCD00)", borderRadius: 6, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, color: "#FFFFFF" }} aria-hidden="true">⬡</div>
          <span style={{ fontFamily: "var(--font-head)", fontWeight: 600, color: "var(--text)" }}>Supply<span style={{ color: "var(--primary)" }}>Chain7VN</span></span>
        </div>
        <div>© 2026 SupplyChain7VN · Nền tảng quản lý chuỗi cung ứng B2B</div>
      </footer>
    </div>
  );
};
