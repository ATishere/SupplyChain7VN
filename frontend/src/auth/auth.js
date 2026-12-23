export const getToken = () => localStorage.getItem("token");
export const AUTH_KEY = "auth";
export const CUSTOMER_KEY = "customer";

// ── Vai trò (RBAC) ───────────────────────────────────────────────────────────
// Nguồn sự thật: claim "role" trong JWT do backend cấp (backend/app.py: auth_login).
// KHÔNG bao giờ mặc định về "admin" khi thiếu role.
export const ADMIN_ROLE_IDS = ["admin"];
export const ORG_ROLE_IDS   = ["org_manager", "org_staff"];
export const normalizeRole  = (role) => String(role ?? "").trim().toLowerCase();
export const isAdminRole    = (role) => ADMIN_ROLE_IDS.includes(normalizeRole(role));
export const isOrgRole      = (role) => ORG_ROLE_IDS.includes(normalizeRole(role));
export const isSupplierRole = (role) => normalizeRole(role) === "supplier";
export const isKnownRole    = (role) => isAdminRole(role) || isOrgRole(role) || isSupplierRole(role) || normalizeRole(role) === "customer";
export const homePageFor    = (role) => (isOrgRole(role) ? "orgDashboard" : isSupplierRole(role) ? "supplierOrders" : "dashboard");

export const decodeJwt = (token) => {
  try {
    const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(decodeURIComponent(escape(atob(base64))));
  } catch { return null; }
};

export const tokenExpired = (token) => {
  const p = decodeJwt(token);
  if (!p || !p.exp) return false;
  return p.exp * 1000 <= Date.now();
};

export const hasValidToken = () => {
  const t = getToken();
  if (!t) return false;
  if (tokenExpired(t)) {
    localStorage.removeItem("token");
    localStorage.removeItem(AUTH_KEY);
    localStorage.removeItem(CUSTOMER_KEY);
    return false;
  }
  return true;
};

export const setAuth = (screen, extra = {}) => {
  const p = decodeJwt(getToken()) || {};
  const auth = {
    screen,
    username: extra.username || p.username || p.sub || "",
    role: normalizeRole(extra.role || p.role),
    full_name: extra.full_name || p.full_name || "",
    organization_id: extra.organization_id !== undefined ? extra.organization_id : (p.organization_id ?? null),
    customer_id: extra.customer_id !== undefined ? extra.customer_id : (p.customer_id ?? null),
    organization: extra.organization || null,
  };
  localStorage.setItem(AUTH_KEY, JSON.stringify(auth));
  return auth;
};

export const getAuth = () => {
  try { return JSON.parse(localStorage.getItem(AUTH_KEY)) || null; }
  catch { return null; }
};

export const clearAuth = () => {
  localStorage.removeItem(AUTH_KEY);
  localStorage.removeItem(CUSTOMER_KEY);
};

export const bootstrapAuth = () => {
  if (!hasValidToken()) return { screen: "landing", user: null };
  const cached = getAuth() || {};
  const p = decodeJwt(getToken()) || {};
  const role = normalizeRole(p.role || cached.role);
  if (!isKnownRole(role)) return { screen: "landing", user: null };
  const user = {
    username: cached.username || p.username || p.sub || "",
    role,
    full_name: cached.full_name || p.full_name || "",
    organization_id: p.organization_id ?? cached.organization_id ?? null,
    customer_id: p.customer_id ?? cached.customer_id ?? null,
    organization: cached.organization || null,
  };
  if (role === "customer") return { screen: "customer", user };
  const screen = ["app", "login"].includes(cached.screen) ? cached.screen : "app";
  return { screen, user };
};

export const NAV = [
  { id:"dashboard", icon:"◈",  label:"Tổng quan" },
  { id:"suppliers", icon:"🏭", label:"Nhà cung cấp", group:"Danh mục" },
  { id:"products",  icon:"📦", label:"Sản phẩm", group:"Danh mục" },
  { id:"warehouses",icon:"🏗", label:"Kho hàng", group:"Danh mục" },
  { id:"customers", icon:"👥", label:"Khách hàng", group:"Danh mục" },
  { id:"organizations", icon:"🏢", label:"Tổ chức", group:"Danh mục" },
  { id:"approvals", icon:"✔", label:"Phê duyệt", group:"Mua hàng" },
  { id:"replenishment", icon:"🔁", label:"Đề xuất nhập hàng", group:"Mua hàng" },
  { id:"procurement", icon:"🧾", label:"Mua hàng (PR/PO)", group:"Mua hàng" },
  { id:"purchaseOrders", icon:"📥", label:"Nhập hàng", group:"Mua hàng" },
  { id:"rfqs",      icon:"📨", label:"Báo giá (RFQ)", group:"Mua hàng" },
  { id:"supplierStats", icon:"📈", label:"Đánh giá NCC", group:"Mua hàng" },
  { id:"cpr",       icon:"📝", label:"Yêu cầu KH (CPR)", group:"Bán hàng" },
  { id:"orders",    icon:"🛒", label:"Đơn hàng", group:"Bán hàng" },
  { id:"returns",   icon:"↩",  label:"Trả hàng", group:"Bán hàng" },
  { id:"receivables", icon:"💰", label:"Công nợ phải thu", group:"Bán hàng" },
  { id:"production", icon:"🏭", label:"Sản xuất (CTP)", group:"Kho" },
  { id:"inventory", icon:"📋", label:"Tồn kho", group:"Kho" },
  { id:"stocktake", icon:"🧮", label:"Kiểm kê", group:"Kho" },
  { id:"ledger",    icon:"📚", label:"Sổ kho", group:"Kho" },
  { id:"users",     icon:"👤", label:"Tài khoản", group:"Hệ thống" },
];

export const NAV_ORG = [
  { id:"orgDashboard", icon:"◈", label:"Tổng quan" },
  { id:"orgProfile",   icon:"🏢", label:"Hồ sơ doanh nghiệp" },
  { id:"orgCatalog",   icon:"📦", label:"Danh mục sản phẩm" },
  { id:"orgRequests",  icon:"🧾", label:"Yêu cầu mua hàng" },
  { id:"orders",       icon:"🛒", label:"Đơn hàng doanh nghiệp" },
  { id:"returns",      icon:"↩",  label:"Yêu cầu trả hàng" },
];

export const NAV_ORG_MANAGER = { id:"orgMembers", icon:"👥", label:"Quản lý thành viên" };

export const NAV_SUPPLIER = [
  { id:"supplierOrders", icon:"📥", label:"Đơn mua hàng" },
  { id:"supplierRfqs",   icon:"📨", label:"Yêu cầu báo giá" },
];

export const navForRole = (role) => {
  if (isSupplierRole(role)) return NAV_SUPPLIER;
  if (isOrgRole(role)) {
    return normalizeRole(role) === "org_manager" ? [...NAV_ORG, NAV_ORG_MANAGER] : NAV_ORG;
  }
  if (isAdminRole(role)) return NAV;
  return [];
};
