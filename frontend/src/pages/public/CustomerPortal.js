import { useState, useEffect, useRef } from "react";
import { request, apiFetch, apiPost, apiPut, apiPatch } from "../../api/client";
import { CUSTOMER_KEY, setAuth } from "../../auth/auth";
import { fmtVnd, catVi, unitVi } from "../../utils/format";
import {
  GlassCard, GlassInput, Label, ProfileRow, IdBadge,
  StatusBadge, EmptyState, SkeletonRow, SkeletonCard,
  TableHeader, ColdStartBanner, askConfirm, showToast,
} from "../../components/ui";
import { PromiseModal } from "../../components/orders/PromiseModal";
import { ShipmentModal } from "../../components/orders/ShipmentModal";
import { PayButton } from "../../components/finance/PayOnline";
import { todayIso } from "../../utils/promise";
import { ReturnModal } from "../../components/orders/ReturnModal";
import { ChangePasswordModal } from "../../components/account/ChangePasswordModal";
import { productSummary } from "../../utils/orders";

export const CustomerPortal = ({ onBack }) => {
  const restoredCustomer = (() => {
    try { return JSON.parse(localStorage.getItem(CUSTOMER_KEY)) || null; }
    catch { return null; }
  })();
  const [step, setStep] = useState(restoredCustomer ? "portal" : "login");
  const [customerId, setCustomerId] = useState(restoredCustomer?.CustomerID || "");
  const [password, setPassword] = useState("");
  const [customer, setCustomer] = useState(restoredCustomer);
  const [loginErr, setLoginErr] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);
  const [tab, setTab] = useState("products");
  const [products, setProducts] = useState([]);
  const [myOrders, setMyOrders] = useState([]);
  const [loadingProducts, setLoadingProducts] = useState(false);
  const [loadingOrders, setLoadingOrders] = useState(false);
  const [requesting, setRequesting] = useState(null);
  const [stock, setStock] = useState({});
  const [qtyById, setQtyById] = useState({});
  const [dateById, setDateById] = useState({});
  const [promiseTarget, setPromiseTarget] = useState(null);
  const [profileForm, setProfileForm] = useState({ ContactNumber: "", Address: "" });
  const [savingProfile, setSavingProfile] = useState(false);
  const [cancelling, setCancelling] = useState(null);
  const [returns, setReturns] = useState([]);
  const [loadingReturns, setLoadingReturns] = useState(false);
  const [returnTarget, setReturnTarget] = useState(null);
  const [shipmentTarget, setShipmentTarget] = useState(null);
  const inFlightRef = useRef(new Set());
  const [changingPassword, setChangingPassword] = useState(false);

  const handleLogin = async () => {
    if (!customerId.trim()) { setLoginErr("Vui lòng nhập mã khách hàng."); return; }
    if (!password) { setLoginErr("Vui lòng nhập mật khẩu."); return; }
    setLoginLoading(true);
    setLoginErr("");
    try {
      const res = await request("/auth/customer-login", "POST", { customer_id: customerId.trim(), password });
      localStorage.setItem("token", res.access_token);
      localStorage.setItem(CUSTOMER_KEY, JSON.stringify(res.customer));
      setAuth("customer", { username: res.customer.CustomerID, role: "customer" });
      setCustomer(res.customer);
      setStep("portal");
      loadProducts();
      loadOrders(res.customer.CustomerID);
      loadReturns();
    } catch (e) {
      setLoginErr(e.message || "Lỗi kết nối. Vui lòng thử lại.");
    }
    setLoginLoading(false);
  };

  const loadProducts = () => {
    setLoadingProducts(true);
    Promise.all([apiFetch("/products"), apiFetch("/inventory")])
      .then(([p, inv]) => {
        setProducts(p);
        const stockMap = {};
        inv.forEach(i => {
          stockMap[i.ProductID] = (stockMap[i.ProductID] || 0) + (parseInt(i.QuantityAvailable, 10) || 0);
        });
        setStock(stockMap);
        setLoadingProducts(false);
      })
      .catch(e => { showToast(e.message || "Không tải được sản phẩm.", "error"); setLoadingProducts(false); });
  };

  const loadOrders = (cid) => {
    setLoadingOrders(true);
    Promise.all([apiFetch("/orders"), apiFetch("/products")]).then(([orders, prods]) => {
      const mine = orders.filter(o => o.CustomerID === (cid || customer?.CustomerID));
      const enriched = mine.map(o => ({ ...o, productName: prods.find(p => p.ProductID === o.ProductID)?.ProductName || o.ProductID }));
      setMyOrders(enriched);
      setLoadingOrders(false);
    }).catch(e => { showToast(e.message || "Không tải được đơn hàng.", "error"); setLoadingOrders(false); });
  };

  const loadReturns = () => {
    setLoadingReturns(true);
    apiFetch("/returns").then(d => { setReturns(d); setLoadingReturns(false); })
      .catch(e => { showToast(e.message || "Không tải được yêu cầu trả hàng.", "error"); setLoadingReturns(false); });
  };

  useEffect(() => {
    if (step === "portal" && customer) {
      loadProducts();
      loadOrders(customer.CustomerID);
      loadReturns();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (customer) {
      setProfileForm({ ContactNumber: customer.ContactNumber || "", Address: customer.Address || "" });
    }
  }, [customer]);

  const requestProduct = async (product) => {
    if (inFlightRef.current.has(product.ProductID)) return;
    const qty = Math.max(1, parseInt(qtyById[product.ProductID] || 1, 10) || 1);
    const available = stock[product.ProductID] || 0;
    if (available < 1) {
      showToast(`Sản phẩm "${product.ProductName}" đã hết hàng.`, "error");
      return;
    }
    if (qty > available) {
      showToast(`Sản phẩm "${product.ProductName}" chỉ còn ${available} ${unitVi(product)}.`, "error");
      return;
    }
    inFlightRef.current.add(product.ProductID);
    setRequesting(product.ProductID);
    try {
      await apiPost("/orders", {
        OrderDate: new Date().toISOString().split("T")[0],
        ProductID: product.ProductID,
        Quantity: qty,
        RequestedDate: dateById[product.ProductID] || undefined,
      });
      showToast(`Đã gửi yêu cầu ${qty} "${product.ProductName}"! Admin sẽ xem xét.`);
      setQtyById(q => ({ ...q, [product.ProductID]: 1 }));
      setDateById(d => ({ ...d, [product.ProductID]: "" }));
      loadOrders(customer.CustomerID);
      setTab("orders");
    } catch (e) {
      showToast(e.message || "Gửi yêu cầu thất bại. Vui lòng thử lại.", "error");
    } finally {
      inFlightRef.current.delete(product.ProductID);
      setRequesting(null);
    }
  };

  const saveProfile = async () => {
    const contactNumber = profileForm.ContactNumber.trim();
    const address = profileForm.Address.trim();
    if (!contactNumber || !address) {
      showToast("Vui lòng nhập đầy đủ số điện thoại và địa chỉ.", "error");
      return;
    }
    setSavingProfile(true);
    try {
      await apiPut(`/customers/${customer.CustomerID}`, { ContactNumber: contactNumber, Address: address });
      const updated = { ...customer, ContactNumber: contactNumber, Address: address };
      setCustomer(updated);
      localStorage.setItem(CUSTOMER_KEY, JSON.stringify(updated));
      showToast("Đã cập nhật hồ sơ cá nhân.");
    } catch (e) {
      showToast(e.message || "Cập nhật hồ sơ thất bại.", "error");
    }
    setSavingProfile(false);
  };

  const cancelOrder = async (order) => {
    if (!await askConfirm(`Bạn chắc chắn muốn hủy đơn ${order.OrderID}?`)) return;
    setCancelling(order.OrderID);
    try {
      await apiPatch(`/orders/${order.OrderID}/status`, { Status: "Cancelled" });
      showToast(`Đã hủy đơn ${order.OrderID}.`);
      loadOrders(customer.CustomerID);
    } catch (e) {
      showToast(e.message || "Không hủy được đơn hàng.", "error");
    }
    setCancelling(null);
  };

  if (step === "login") {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 16, background: "var(--bg)" }}>
        <div className="fade-up" style={{ width: "100%", maxWidth: 400 }}>
          <div style={{ textAlign: "center", marginBottom: 28 }}>
            <div style={{ width: 64, height: 64, margin: "0 auto 14px", background: "var(--primary-soft)", border: "1px solid var(--primary-soft-border)", borderRadius: 16, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 30 }} aria-hidden="true">🛒</div>
            <h1 style={{ fontFamily: "var(--font-head)", fontSize: 26, fontWeight: 700 }}>Cổng khách hàng</h1>
            <div style={{ color: "var(--text-muted)", fontSize: 12, letterSpacing: 2, marginTop: 4 }}>SupplyChain7VN · TRUY CẬP KHÁCH HÀNG</div>
          </div>

          <ColdStartBanner />

          <div className="glass" style={{ padding: 28, position: "relative" }}>
            <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 3, background: "var(--primary)", borderRadius: "12px 12px 0 0" }} />
            <div style={{ marginBottom: 16 }}>
              <Label>MÃ KHÁCH HÀNG CỦA BẠN</Label>
              <GlassInput placeholder="VD: C001, C002, C003..." value={customerId} onChange={e => setCustomerId(e.target.value)} />
            </div>
            <div style={{ marginBottom: 20 }}>
              <Label>MẬT KHẨU</Label>
              <GlassInput type="password" placeholder="••••••••" value={password} onChange={e => setPassword(e.target.value)} onKeyDown={e => e.key === "Enter" && handleLogin()} />
            </div>
            {loginErr && (
              <div role="alert" style={{ background: "var(--status-danger-bg)", border: "1px solid var(--status-danger-border)", borderRadius: 8, padding: "10px 14px", color: "var(--status-danger-fg)", fontSize: 13, marginBottom: 16 }}>
                {loginErr}
              </div>
            )}
            <button type="button" className="btn-teal" onClick={handleLogin} disabled={loginLoading} style={{ width: "100%", padding: "12px", fontSize: 15 }}>
              {loginLoading ? "Đang kiểm tra..." : "Vào cổng →"}
            </button>
            <button type="button" className="btn-ghost" onClick={onBack} style={{ width: "100%", marginTop: 10 }}>
              ← Quay lại đăng nhập
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div style={{ minHeight: "100vh", background: "var(--bg)", color: "var(--text)" }}>
      <header style={{ background: "var(--surface)", borderBottom: "1px solid var(--border)", padding: "14px 32px", display: "flex", flexWrap: "wrap", gap: 12, justifyContent: "space-between", alignItems: "center", position: "sticky", top: 0, zIndex: 100 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 38, height: 38, background: "var(--primary-soft)", border: "1px solid var(--primary-soft-border)", borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18 }} aria-hidden="true">🛒</div>
          <div>
            <div style={{ fontFamily: "var(--font-head)", fontSize: 17, fontWeight: 700 }}>Cổng khách hàng</div>
            <div style={{ fontSize: 11, color: "var(--text-muted)", letterSpacing: 1 }}>SupplyChain7VN</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ textAlign: "right" }}>
            <div style={{ fontSize: 14, fontWeight: 600 }}>{customer?.CustomerName}</div>
            <div style={{ fontSize: 11, color: "var(--primary-soft-text)", fontWeight: 600 }}>{customer?.CustomerID}</div>
          </div>
          <div style={{ width: 38, height: 38, background: "var(--primary)", color: "var(--primary-fg)", borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 16, fontWeight: 700 }} aria-hidden="true">
            {customer?.CustomerName?.charAt(0) || "?"}
          </div>
          <button type="button" className="btn-ghost" onClick={() => setChangingPassword(true)}>Đổi mật khẩu</button>
          <button type="button" className="btn-danger" onClick={onBack}>Đăng xuất</button>
        </div>
      </header>

      <main style={{ maxWidth: 1120, margin: "0 auto", padding: "28px 24px" }}>
        <ColdStartBanner />

        <div className="fade-up" style={{ marginBottom: 24 }}>
          <h1 style={{ fontFamily: "var(--font-head)", fontSize: 24, fontWeight: 700, marginBottom: 6 }}>
            Chào mừng trở lại, {customer?.CustomerName?.split(" ")[0]}!
          </h1>
          <div style={{ color: "var(--text-muted)", fontSize: 13, marginBottom: 4 }}>
            {customer?.CustomerType === "Business"
              ? <>🏢 Tài khoản Doanh nghiệp · MST: {customer?.TaxCode || "—"}</>
              : <>👤 Tài khoản Cá nhân</>}
          </div>
          <div style={{ color: "var(--text-secondary)", fontSize: 14 }}>
            Duyệt sản phẩm và gửi yêu cầu — yêu cầu của bạn sẽ được gửi trực tiếp đến đội ngũ xử lý.
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 24 }}>
          {[
            { id: "products", label: "🛍 Duyệt sản phẩm" },
            { id: "orders",   label: `📋 Đơn hàng của tôi ${myOrders.length > 0 ? `(${myOrders.length})` : ""}` },
            { id: "returns",  label: `↩ Yêu cầu trả hàng ${returns.length > 0 ? `(${returns.length})` : ""}` },
            { id: "profile",  label: "👤 Hồ sơ cá nhân" },
          ].map(t => (
            <button key={t.id} type="button"
              onClick={() => { setTab(t.id); if (t.id === "orders") loadOrders(customer.CustomerID); if (t.id === "returns") loadReturns(); }}
              className={tab === t.id ? "btn-primary" : "btn-ghost"}
              style={{ padding: "9px 18px", fontSize: 13 }}>
              {t.label}
            </button>
          ))}
        </div>

        {tab === "products" && (
          <div className="fade-up">
            {loadingProducts ? (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 16 }}>
                {[1, 2, 3, 4, 5, 6].map(i => <SkeletonCard key={i} h={200} />)}
              </div>
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 16 }}>
                {products.map((p) => {
                  const isRequesting = requesting === p.ProductID;
                  const available = stock[p.ProductID] || 0;
                  const outOfStock = available < 1;
                  const qty = Math.max(1, parseInt(qtyById[p.ProductID] || 1, 10) || 1);
                  const lineTotal = (parseFloat(p.UnitPrice) || 0) * qty;
                  return (
                    <div key={p.ProductID} className="glass" style={{ padding: 20, position: "relative", overflow: "hidden" }}>
                      <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 3, background: "var(--primary)" }} />
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
                        <IdBadge id={p.ProductID} />
                        <span style={{ background: "var(--surface-subtle)", color: "var(--text-secondary)", border: "1px solid var(--border)", padding: "3px 10px", borderRadius: 6, fontSize: 11 }}>{catVi(p.Category)}</span>
                      </div>
                      <div style={{ fontFamily: "var(--font-head)", fontSize: 16, fontWeight: 600, marginBottom: 8, lineHeight: 1.3 }}>{p.ProductName}</div>
                      <div className="tabular-nums" style={{ fontFamily: "var(--font-head)", fontSize: 22, fontWeight: 700, color: "var(--text)", marginBottom: 4 }}>
                        {fmtVnd(p.UnitPrice)}
                      </div>
                      <div style={{ fontSize: 12, color: outOfStock ? "var(--status-danger-fg)" : "var(--text-muted)", marginBottom: 14 }}>
                        {outOfStock ? "Hết hàng" : `Còn ${available} ${unitVi(p)}`}
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
                        <label htmlFor={`qty-${p.ProductID}`} style={{ fontSize: 12, color: "var(--text-muted)", whiteSpace: "nowrap" }}>Số lượng</label>
                        <input
                          id={`qty-${p.ProductID}`}
                          type="number"
                          min={1}
                          step={1}
                          max={outOfStock ? undefined : available}
                          value={qty}
                          disabled={outOfStock || isRequesting}
                          onChange={e => {
                            const v = Math.max(1, parseInt(e.target.value, 10) || 1);
                            setQtyById(q => ({ ...q, [p.ProductID]: outOfStock ? 1 : Math.min(v, available) }));
                          }}
                          className="glass-input"
                          style={{ width: 84, padding: "6px 10px", fontSize: 13, textAlign: "right" }}
                        />
                      </div>
                      <div style={{ marginBottom: 10 }}>
                        <label htmlFor={`date-${p.ProductID}`} style={{ display: "block", fontSize: 12, color: "var(--text-muted)", marginBottom: 4 }}>Ngày muốn nhận (không bắt buộc)</label>
                        <input id={`date-${p.ProductID}`} type="date" className="glass-input" min={todayIso()} value={dateById[p.ProductID] || ""} disabled={outOfStock || isRequesting}
                          onChange={e => setDateById(d => ({ ...d, [p.ProductID]: e.target.value }))} />
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14, fontSize: 13 }}>
                        <span style={{ color: "var(--text-muted)" }}>Tổng tiền tạm tính</span>
                        <span className="tabular-nums" style={{ fontWeight: 700 }}>{fmtVnd(lineTotal)}</span>
                      </div>
                      <button type="button" className="btn-primary" onClick={() => requestProduct(p)} disabled={isRequesting || outOfStock} style={{ width: "100%" }}>
                        {outOfStock ? "Hết hàng" : isRequesting ? "Đang gửi yêu cầu..." : "Yêu cầu sản phẩm này →"}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {tab === "orders" && (
          <div className="fade-up">
            {loadingOrders ? (
              <GlassCard style={{ padding: 0, overflow: "hidden" }}>
                <table style={{ width: "100%", borderCollapse: "collapse" }}>
                  <tbody>{[1, 2, 3].map(i => <SkeletonRow key={i} />)}</tbody>
                </table>
              </GlassCard>
            ) : myOrders.length === 0 ? (
              <GlassCard style={{ padding: 0 }}>
                <EmptyState icon="🛍" title="Chưa có đơn hàng" sub="Duyệt tab sản phẩm và gửi yêu cầu — đơn hàng sẽ xuất hiện ở đây!" action={() => setTab("products")} actionLabel="Duyệt sản phẩm →" />
              </GlassCard>
            ) : (
              <GlassCard style={{ padding: 0, overflow: "hidden" }}>
                <div style={{ overflowX: "auto" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                    <TableHeader cols={["Mã đơn", "Sản phẩm", "Ngày", "Số tiền", "Trạng thái", "Thao tác"]} />
                    <tbody>
                      {myOrders.map(o => (
                        <tr key={o.OrderID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
                          <td style={{ padding: "12px 16px" }}><IdBadge id={o.OrderID} /></td>
                          <td style={{ padding: "12px 16px", fontWeight: 600 }}>{productSummary(o.productName, o)}</td>
                          <td style={{ padding: "12px 16px", color: "var(--text-muted)" }}>{o.OrderDate}</td>
                          <td className="tabular-nums" style={{ padding: "12px 16px", fontWeight: 700 }}>{fmtVnd(o.Bill)}</td>
                          <td style={{ padding: "12px 16px" }}><StatusBadge status={o.Status} /></td>
                          <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>
                            {!["Rejected", "Cancelled"].includes(o.Status) && (
                              <button type="button" className="btn-teal" onClick={() => setPromiseTarget(o)} style={{ padding: "5px 12px", fontSize: 12, marginRight: 8 }}>Ngày giao</button>
                            )}
                            {["Accepted", "Processing", "Completed"].includes(o.Status) && (
                              <button type="button" className="btn-ghost" onClick={() => setShipmentTarget(o)} style={{ padding: "5px 12px", fontSize: 12, marginRight: 8 }}>Đợt giao</button>
                            )}
                            {["Accepted", "Processing", "Completed"].includes(o.Status) && (
                              <PayButton orderId={o.OrderID} style={{ padding: "5px 12px", fontSize: 12, marginRight: 8 }} />
                            )}
                            {o.Status === "Pending" ? (
                              <button type="button" className="btn-danger" onClick={() => cancelOrder(o)} disabled={cancelling === o.OrderID} style={{ padding: "5px 12px", fontSize: 12 }}>
                                {cancelling === o.OrderID ? "Đang hủy..." : "Hủy đơn"}
                              </button>
                            ) : o.Status === "Completed" ? (
                              <button type="button" className="btn-ghost" onClick={() => setReturnTarget(o)} style={{ padding: "5px 12px", fontSize: 12 }}>
                                Trả hàng
                              </button>
                            ) : (
                              <span style={{ color: "var(--text-muted)", fontSize: 12 }}>—</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </GlassCard>
            )}
          </div>
        )}

        {tab === "returns" && (
          <div className="fade-up">
            {loadingReturns ? (
              <GlassCard style={{ padding: 0, overflow: "hidden" }}>
                <table style={{ width: "100%", borderCollapse: "collapse" }}><tbody>{[1, 2, 3].map(i => <SkeletonRow key={i} />)}</tbody></table>
              </GlassCard>
            ) : returns.length === 0 ? (
              <GlassCard style={{ padding: 0 }}>
                <EmptyState icon="↩" title="Chưa có yêu cầu trả hàng" sub="Bạn có thể gửi yêu cầu trả hàng từ đơn đã hoàn tất trong tab Đơn hàng." action={() => setTab("orders")} actionLabel="Xem đơn hàng →" />
              </GlassCard>
            ) : (
              <GlassCard style={{ padding: 0, overflow: "hidden" }}>
                <div style={{ overflowX: "auto" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                    <TableHeader cols={["Mã yêu cầu", "Đơn gốc", "Sản phẩm", "SL", "Lý do", "Số tiền cần hoàn", "Trạng thái"]} />
                    <tbody>
                      {returns.map(r => (
                        <tr key={r.ReturnID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
                          <td style={{ padding: "12px 16px" }}><IdBadge id={r.ReturnID} /></td>
                          <td style={{ padding: "12px 16px", color: "var(--text-muted)" }}>{r.OriginalOrderID}</td>
                          <td style={{ padding: "12px 16px", fontWeight: 600 }}>{r.ProductName}</td>
                          <td className="tabular-nums" style={{ padding: "12px 16px", textAlign: "right" }}>{r.Quantity} {r.Unit || ""}</td>
                          <td style={{ padding: "12px 16px", color: "var(--text-muted)", maxWidth: 200, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.Reason}>{r.Reason}</td>
                          <td className="tabular-nums" style={{ padding: "12px 16px", textAlign: "right", fontWeight: 600 }}>{["Approved", "Received"].includes(r.Status) ? fmtVnd(r.RefundAmount) : "—"}
                            {r.RefundStatus === "Pending" && ["Approved", "Received"].includes(r.Status) && <div style={{ fontSize: 10, color: "var(--status-warning-fg)", fontWeight: 400 }}>Chờ hoàn tiền</div>}
                          </td>
                          <td style={{ padding: "12px 16px" }}><StatusBadge status={r.Status} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </GlassCard>
            )}
          </div>
        )}

        {tab === "profile" && (
          <div className="fade-up">
            <GlassCard style={{ maxWidth: 640 }}>
              <div style={{ fontFamily: "var(--font-head)", fontSize: 18, fontWeight: 600, marginBottom: 20 }}>Hồ sơ cá nhân</div>
              <div style={{ display: "grid", gap: 14 }}>
                <ProfileRow label="MÃ KHÁCH HÀNG" value={customer?.CustomerID} />
                <ProfileRow label="TÊN KHÁCH HÀNG" value={customer?.CustomerName} />
                <div>
                  <Label>SỐ ĐIỆN THOẠI</Label>
                  <GlassInput value={profileForm.ContactNumber} onChange={e => setProfileForm({ ...profileForm, ContactNumber: e.target.value })} />
                </div>
                <div>
                  <Label>ĐỊA CHỈ</Label>
                  <GlassInput value={profileForm.Address} onChange={e => setProfileForm({ ...profileForm, Address: e.target.value })} />
                </div>
                <ProfileRow label="LOẠI KHÁCH HÀNG" value={customer?.CustomerType === "Business" ? "Doanh nghiệp" : "Cá nhân"} />
                <ProfileRow label="MÃ SỐ THUẾ" value={customer?.TaxCode} />
                <div style={{ display: "flex", gap: 10, marginTop: 6 }}>
                  <button type="button" className="btn-primary" onClick={saveProfile} disabled={savingProfile}>
                    {savingProfile ? "Đang lưu..." : "Lưu thay đổi"}
                  </button>
                  <button type="button" className="btn-ghost" onClick={() => setProfileForm({ ContactNumber: customer?.ContactNumber || "", Address: customer?.Address || "" })}>
                    Hoàn tác
                  </button>
                </div>
              </div>
            </GlassCard>
          </div>
        )}
      </main>

      {changingPassword && <ChangePasswordModal onClose={() => setChangingPassword(false)} onDone={onBack} />}

      {promiseTarget && <PromiseModal order={promiseTarget} products={products} onClose={() => setPromiseTarget(null)} />}

      {shipmentTarget && <ShipmentModal order={shipmentTarget} isAdmin={false} onClose={() => setShipmentTarget(null)} />}
      {returnTarget && (
        <ReturnModal
          order={returnTarget}
          onClose={() => setReturnTarget(null)}
          onSubmitted={() => { setReturnTarget(null); loadReturns(); setTab("returns"); }}
        />
      )}
    </div>
  );
};
