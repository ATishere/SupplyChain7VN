import { getToken, clearAuth } from "../auth/auth";

export const API = process.env.REACT_APP_API_URL || "http://localhost:5000/api";

// Theo dõi các request chậm (> 3s) để báo người dùng khi backend Render đang cold-start (~60s).
const _statusListeners = new Set();
let _slowCount = 0;

const notifyStatus = () => {
  const waking = _slowCount > 0;
  _statusListeners.forEach((fn) => fn({ waking, slowCount: _slowCount }));
};

export const subscribeServerStatus = (fn) => {
  _statusListeners.add(fn);
  fn({ waking: _slowCount > 0, slowCount: _slowCount });
  return () => _statusListeners.delete(fn);
};

export const authHeaders = (extra = {}) => {
  const t = getToken();
  return { ...(t ? { Authorization: `Bearer ${t}` } : {}), ...extra };
};

export const parseResp = async (r) => {
  if (!r.ok) {
    let msg = `Lỗi ${r.status}`;
    try {
      const b = await r.json();
      if (b && (b.error || b.msg)) msg = b.error || b.msg;
    } catch {}
    const err = new Error(msg);
    err.status = r.status;
    throw err;
  }
  return r.json();
};

export const request = (path, method = "GET", body) => {
  let markedSlow = false;
  const timer = setTimeout(() => {
    markedSlow = true;
    _slowCount += 1;
    notifyStatus();
  }, 3000);

  return fetch(`${API}${path}`, {
    method,
    headers: body ? authHeaders({ "Content-Type": "application/json" }) : authHeaders(),
    body: body ? JSON.stringify(body) : undefined,
  })
    .then(async (r) => {
      if (r.status === 401 && !path.startsWith("/auth/")) {
        localStorage.removeItem("token");
        clearAuth();
        window.location.reload();
        throw new Error("Phiên đăng nhập hết hạn. Vui lòng đăng nhập lại.");
      }
      return parseResp(r);
    })
    .finally(() => {
      clearTimeout(timer);
      if (markedSlow) {
        _slowCount = Math.max(0, _slowCount - 1);
        notifyStatus();
      }
    });
};

export const apiFetch = (path) => request(path);
export const apiPost  = (path, body) => request(path, "POST", body);
export const apiPut   = (path, body) => request(path, "PUT", body);
export const apiDel   = (path)       => request(path, "DELETE");
export const apiPatch = (path, body) => request(path, "PATCH", body);
