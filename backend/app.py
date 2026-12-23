import os
import re
import json
import unicodedata
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from flask import Flask, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, verify_jwt_in_request, get_jwt
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.exceptions import HTTPException
import bcrypt
import mysql.connector
from mysql.connector import IntegrityError, errorcode
from db import get_connection
import access
import approvals
import bins
import demand
import finance
import production
import replenishment
import supply
import supplier_stats
import vnpay
from core_utils import (
    to_money, parse_vat_rate, calc_line_bill, calc_vat, calc_refund,
    validate_new_password, parse_int, MAX_PASSWORD_BYTES,
)
from dotenv import load_dotenv
load_dotenv()

app = Flask(__name__)

# Sau reverse proxy (Render...) request.remote_addr là IP của proxy. Nếu không
# giải mã X-Forwarded-For thì rate limit theo IP sẽ gom MỌI người dùng vào một
# bộ đếm. Đặt TRUST_PROXY_HOPS = số lớp proxy tin cậy (Render: 1). Mặc định 0
# để tránh giả mạo X-Forwarded-For khi chạy trực tiếp.
def configure_proxy(flask_app, hops):
    """Tin đúng `hops` lớp proxy: IP client lấy từ phần tử cuối của X-Forwarded-For do proxy ghi.
    hops=0: không tin header nào (chạy trực tiếp)."""
    if hops > 0:
        flask_app.wsgi_app = ProxyFix(flask_app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)
    return flask_app


configure_proxy(app, int(os.environ.get("TRUST_PROXY_HOPS", "0") or 0))


@app.after_request
def security_headers(response):
    """Header bảo mật cho API (OWASP A05). API chỉ trả JSON nên CSP chặt ở frontend, không ở đây."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-site")
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response

# ══════════════════════════════════════════════════════
#  JWT HARDENING (VULN-10 ADVANCED: Algorithm Confusion & Key Strength)
# ══════════════════════════════════════════════════════
_jwt_secret = os.environ.get("JWT_SECRET_KEY")
if not _jwt_secret:
    raise ValueError("JWT_SECRET_KEY environment variable is not set. Refusing to start.")
if len(_jwt_secret) < 32:
    raise ValueError("JWT_SECRET_KEY must be at least 32 characters long to withstand brute-force attacks.")

app.config["JWT_SECRET_KEY"] = _jwt_secret
app.config["JWT_ALGORITHM"] = "HS256"
# Explicitly whitelist decode algorithms to strictly reject alg='none' or algorithm confusion
app.config["JWT_DECODE_ALGORITHMS"] = ["HS256"]
# Thời hạn access token (mặc định 60 phút; thư viện mặc định 15 phút làm người dùng
# bị văng giữa phiên vì chưa có refresh token). Trạng thái tài khoản được kiểm tra
# lại ở DB trên mỗi request nên token dài hơn không làm chậm việc thu hồi quyền.
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(
    minutes=int(os.environ.get("JWT_EXPIRES_MINUTES", "60") or 60)
)

jwt = JWTManager(app)

# ══════════════════════════════════════════════════════
#  TOKEN REVOCATION / BLACKLIST & DUMMY HASH FOR TIMING PROTECTION
# ══════════════════════════════════════════════════════
_BLACKLISTED_JTIS = set()

def _bcrypt_rounds():
    """Cost factor của bcrypt (OWASP: tối thiểu 10). Mặc định 12; có thể đặt BCRYPT_ROUNDS khi chạy
    trên CPU yếu (Render free ~0,1 vCPU: cost 12 mất ~3 giây mỗi lần đăng nhập)."""
    try:
        return max(10, min(int(os.environ.get("BCRYPT_ROUNDS", "12")), 14))
    except ValueError:
        return 12

BCRYPT_ROUNDS = _bcrypt_rounds()


def hash_password(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt(BCRYPT_ROUNDS)).decode('utf-8')


def check_password(password, stored_hash):
    """bcrypt 5 ném lỗi khi quá 72 byte. Cắt như bcrypt cũ để hash tạo trước đây vẫn đăng nhập được;
    mật khẩu MỚI quá 72 byte đã bị validate_new_password từ chối."""
    return bcrypt.checkpw(password.encode('utf-8')[:MAX_PASSWORD_BYTES], stored_hash)

# Hash giả cùng cost factor với hash thật để chống Timing Attack
DUMMY_BCRYPT_HASH = bcrypt.hashpw(b"chainsync_timing_attack_mitigation_secret", bcrypt.gensalt(BCRYPT_ROUNDS)).decode('utf-8')


def _rehash_if_needed(user_id, password, stored_hash):
    """Sau khi đăng nhập đúng, nếu hash cũ khác cost hiện hành thì băm lại. Lỗi ở đây không được làm hỏng đăng nhập."""
    try:
        parts = (stored_hash or "").split("$")
        if len(parts) < 4 or int(parts[2]) == BCRYPT_ROUNDS:
            return
        new_hash = bcrypt.hashpw(password.encode('utf-8')[:MAX_PASSWORD_BYTES],
                                 bcrypt.gensalt(BCRYPT_ROUNDS)).decode('utf-8')
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE app_user SET password_hash=%s WHERE id=%s", (new_hash, user_id))
            conn.commit()
            cur.close()
        finally:
            conn.close()
    except Exception as e:
        app.logger.warning("Rehash mật khẩu thất bại (bỏ qua): %s", str(e))

@jwt.token_in_blocklist_loader
def check_if_token_revoked(jwt_header, jwt_payload: dict) -> bool:
    """Fail-closed token revocation checker."""
    try:
        jti = jwt_payload.get("jti")
        if not jti:
            return True  # Fail-closed: missing jti is rejected
        if jti in _BLACKLISTED_JTIS:
            return True
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM revoked_token WHERE jti=%s", (jti,))
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        if row:
            _BLACKLISTED_JTIS.add(jti)
            return True
        return False
    except Exception as e:
        app.logger.warning("Token revocation check exception (fail-closed): %s", str(e))
        return True  # Fail-closed

def init_blacklist_table():
    """Nạp các jti đã thu hồi vào bộ nhớ (bảng revoked_token do schema_v2.sql tạo)."""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT jti FROM revoked_token")
        for row in cursor.fetchall():
            _BLACKLISTED_JTIS.add(row[0])
        cursor.close()
        conn.close()
    except Exception as e:
        app.logger.warning("Could not sync revoked_token on startup: %s", str(e))

init_blacklist_table()


# ══════════════════════════════════════════════════════
#  RATE LIMITING & CORS
# ══════════════════════════════════════════════════════
# RATELIMIT_STORAGE_URI: dùng Redis khi chạy nhiều worker (vd redis://host:6379).
# Mặc định memory:// chỉ chính xác với 1 worker.
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri=os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
)

# Enforce strict CORS whitelist: never allow wildcard '*'
raw_origins = os.environ.get(
    "CORS_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000"
)
CORS_ORIGINS = [
    origin.strip()
    for origin in raw_origins.split(",")
    if origin.strip() and origin.strip() != "*"
]
# max_age: cho trình duyệt nhớ kết quả preflight 1 giờ (Chrome tối đa 2 giờ). Không có nó, mặc định chỉ 5 giây
# và gần như mỗi lệnh gọi API có header Authorization đều kèm thêm một request OPTIONS.
CORS(app, resources={r"/api/*": {"origins": CORS_ORIGINS, "supports_credentials": True, "max_age": 3600}})

# ══════════════════════════════════════════════════════
#  GLOBAL ERROR HANDLERS — always return JSON, never HTML or DB internals
#  (A10:2025 - Mishandling of Exceptional Conditions)
# ══════════════════════════════════════════════════════

@app.errorhandler(mysql.connector.Error)
def handle_mysql_error(e):
    app.logger.error("Database error intercepted: %s", str(e))
    errno = getattr(e, 'errno', None)
    # 1264 vượt miền số, 1265/1366 sai kiểu, 1292 sai ngày, 1406 quá dài, 1690 tràn số, 3819/4025 CHECK
    if errno in (1264, 1265, 1292, 1366, 1406, 1690, 3819, 4025):
        return jsonify({'error': 'Dữ liệu không hợp lệ (quá dài, quá lớn hoặc sai định dạng)', 'code': 400}), 400
    # TiDB hết lượt thử khóa bi quan thì báo mã chung 1105
    tidb_lock = errno == 1105 and 'pessimistic lock retry limit' in str(e)
    if errno in (errorcode.ER_LOCK_DEADLOCK, errorcode.ER_LOCK_WAIT_TIMEOUT) or tidb_lock:
        return jsonify({'error': 'Có thao tác khác đang chạy trên cùng dữ liệu, vui lòng thử lại', 'code': 409}), 409
    if errno in (errorcode.ER_NO_SUCH_TABLE, errorcode.ER_BAD_FIELD_ERROR):
        return jsonify({'error': 'CSDL thiếu bảng hoặc cột. Nạp db_v2/schema_v2.sql rồi chạy python db_v2/migrate.py',
                        'code': 503}), 503
    # Never leak table names, query fragments or column names to client
    return jsonify({'error': 'Database operation failed', 'code': 500}), 500

@app.errorhandler(finance.FinanceError)
def handle_finance_error(e):
    return jsonify({'error': e.message, 'code': e.status}), e.status


@app.errorhandler(approvals.ApprovalError)
def handle_approval_error(e):
    body = {'error': e.message, 'code': e.status}
    if e.error_code:
        body['error_code'] = e.error_code
    return jsonify(body), e.status


@app.errorhandler(production.ProductionError)
def handle_production_error(e):
    return jsonify({'error': e.message, 'code': e.status}), e.status


@app.errorhandler(bins.BinError)
def handle_bin_error(e):
    return jsonify({'error': str(e), 'code': 409}), 409


@app.errorhandler(IntegrityError)
def handle_integrity_error(e):
    """Xóa/sửa bản ghi đang được chứng từ khác tham chiếu => 409 rõ ràng, không phải 500."""
    app.logger.warning("Integrity error intercepted: errno=%s", getattr(e, 'errno', None))
    if getattr(e, 'errno', None) in (errorcode.ER_ROW_IS_REFERENCED, errorcode.ER_ROW_IS_REFERENCED_2):
        return jsonify({
            'error': 'Bản ghi đang được chứng từ khác sử dụng nên không thể xóa. Hãy ngừng sử dụng thay vì xóa.',
            'code': 409,
        }), 409
    if getattr(e, 'errno', None) == errorcode.ER_DUP_ENTRY:
        return jsonify({'error': 'Dữ liệu bị trùng khóa. Vui lòng kiểm tra lại.', 'code': 409}), 409
    return jsonify({'error': 'Dữ liệu không hợp lệ hoặc vi phạm ràng buộc.', 'code': 400}), 400

@app.errorhandler(HTTPException)
def handle_http_error(e):
    return jsonify({'error': e.description, 'code': e.code}), e.code

@app.errorhandler(KeyError)
def handle_key_error(e):
    field = e.args[0] if e.args else 'unknown'
    return jsonify({'error': f'Missing required field: {field}', 'code': 400}), 400

@app.errorhandler(Exception)
def handle_unexpected_error(e):
    if isinstance(e, HTTPException):
        return handle_http_error(e)
    app.logger.exception("Unhandled exception")
    return jsonify({'error': 'Internal server error', 'code': 500}), 500

# ══════════════════════════════════════════════════════
#  JWT — every /api/* route requires a valid token,
#  except the two login endpoints below
# ══════════════════════════════════════════════════════

PUBLIC_PATHS = {"/api/auth/login", "/api/auth/customer-login", "/api/health",
                "/api/payments/vnpay/ipn"}          # IPN: xác thực bằng chữ ký HMAC


def _jwt_expiry_utc(claims):
    """Hạn của token (UTC, không múi giờ) để `jobs.py purge-tokens` biết lúc nào xóa được."""
    exp = (claims or {}).get("exp")
    return datetime.fromtimestamp(int(exp), timezone.utc).replace(tzinfo=None) if exp else None


def _jwt_iat_naive_utc(claims):
    """iat của JWT dưới dạng datetime UTC không múi giờ (so với cột DATETIME UTC)."""
    iat = claims.get("iat")
    if iat is None:
        return None
    return datetime.fromtimestamp(int(iat), timezone.utc).replace(tzinfo=None)


# Render <-> Aiven có độ trễ mạng; mỗi request thêm 1 truy vấn xác minh tài khoản. Có thể
# cache dòng tài khoản trong N giây (ACCOUNT_CACHE_SECONDS). Đánh đổi: khóa tài khoản/đổi
# vai trò có hiệu lực chậm tối đa N giây. Mặc định 0 = luôn kiểm tra DB (chặt nhất).
# Cache là theo từng tiến trình (nhiều worker => mỗi worker một cache).
ACCOUNT_CACHE_SECONDS = float(os.environ.get("ACCOUNT_CACHE_SECONDS", "0") or 0)
_ACCOUNT_CACHE = {}


def invalidate_account_cache(username=None):
    if username is None:
        _ACCOUNT_CACHE.clear()
    else:
        _ACCOUNT_CACHE.pop(username, None)


def _load_account_row(username):
    now = time.monotonic()
    if ACCOUNT_CACHE_SECONDS > 0:
        hit = _ACCOUNT_CACHE.get(username)
        if hit and hit[0] > now:
            return hit[1]
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.role_code AS Role, u.status AS Status,
                   IF(u.role_code IN ('org_manager','org_staff'), c.code, NULL) AS OrganizationID,
                   c.code AS CustomerID, u.password_changed_at AS PasswordChangedAt,
                   IF(c.deleted_at IS NULL, c.status, 'Inactive') AS OrgStatus,
                   s.code AS SupplierID, IF(s.deleted_at IS NULL, s.status, 'Inactive') AS SupplierStatus
            FROM app_user u LEFT JOIN customer c ON c.id = u.customer_id
                 LEFT JOIN supplier s ON s.id = u.supplier_id
            WHERE u.username=%s AND u.deleted_at IS NULL
        """, (username,))
        row = cursor.fetchone()
        cursor.close()
    finally:
        conn.close()
    if ACCOUNT_CACHE_SECONDS > 0 and row:
        if len(_ACCOUNT_CACHE) > 5000:
            _ACCOUNT_CACHE.clear()
        _ACCOUNT_CACHE[username] = (now + ACCOUNT_CACHE_SECONDS, row)
    return row


def check_account_session(claims):
    """Đối chiếu token với DB trên MỖI request (fail-closed).

    Token là bản chụp lúc đăng nhập; không kiểm tra lại thì khóa tài khoản, khóa tổ
    chức, đổi vai trò hay đổi mật khẩu đều không có hiệu lực tới khi token hết hạn.
    Trả về (response, status) nếu phải chặn, ngược lại None.
    """
    username = claims.get("sub")
    try:
        row = _load_account_row(username)
    except Exception as e:
        app.logger.warning("Account session check failed (fail-closed): %s", str(e))
        return jsonify({"error": "Không xác minh được phiên đăng nhập", "code": 401}), 401

    def deny(msg, code=401):
        return jsonify({"error": msg, "code": code}), code

    if not row:
        return deny("Unauthorized: Tài khoản không tồn tại")
    if (row.get("Status") or "Active") != "Active":
        return deny("Tài khoản đã bị vô hiệu hóa")
    token_role = claims.get("role")
    if row.get("Role") != token_role:
        return deny("Phiên đăng nhập đã lỗi thời (vai trò thay đổi). Vui lòng đăng nhập lại")
    if token_role not in access.KNOWN_ROLES:       # loại tài khoản chưa được hỗ trợ
        return deny("Forbidden: Vai trò không được phép truy cập", 403)
    if token_role in ORG_ROLES:
        if not row.get("OrganizationID") or row.get("OrganizationID") != claims.get("organization_id"):
            return deny("Phiên đăng nhập đã lỗi thời (tổ chức thay đổi). Vui lòng đăng nhập lại")
        if (row.get("OrgStatus") or "Active") != "Active":
            return deny("Tổ chức đã ngừng hoạt động", 403)
    if token_role == "customer":
        if row.get("CustomerID") != claims.get("customer_id"):
            return deny("Phiên đăng nhập đã lỗi thời. Vui lòng đăng nhập lại")
        if (row.get("OrgStatus") or "Active") != "Active":
            return deny("Khách hàng đã ngừng hoạt động", 403)
    if token_role == "supplier":
        if not row.get("SupplierID") or row.get("SupplierID") != claims.get("supplier_id"):
            return deny("Phiên đăng nhập đã lỗi thời. Vui lòng đăng nhập lại")
        if row.get("SupplierStatus") != "Active":
            return deny("Nhà cung cấp đã ngừng hoạt động", 403)
    changed = row.get("PasswordChangedAt")
    iat = _jwt_iat_naive_utc(claims)
    if changed and iat is not None and iat < changed:
        return deny("Mật khẩu đã được thay đổi. Vui lòng đăng nhập lại")
    return None


@app.route('/api/health', methods=['GET'])
def health():
    """Điểm kiểm tra sống cho uptime monitor / keep-alive. ?deep=1 kiểm tra cả DB.
    Không lộ thông tin nội bộ."""
    if request.args.get('deep') == '1':
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            conn.close()
        except Exception as e:
            app.logger.error("Health check DB failure: %s", str(e))
            return jsonify({'status': 'degraded'}), 503
    return jsonify({'status': 'ok'})


@app.before_request
def require_jwt():
    """Fail-closed authentication filter for all API routes (OWASP A10:2025)."""
    if request.method == "OPTIONS":          # CORS preflight
        return None
    if not request.path.startswith("/api/"):
        return None
    if request.path in PUBLIC_PATHS:
        return None
    try:
        verify_jwt_in_request()
    except Exception as e:
        app.logger.warning("JWT verification failed (fail-closed): %s", str(e))
        return jsonify({"error": "Unauthorized: Token thiếu, hết hạn hoặc không hợp lệ", "code": 401}), 401
    claims = get_jwt()
    denied = check_account_session(claims)
    if denied:
        return denied
    # Chặn mặc định theo endpoint (access.py). URL không khớp route nào => để Flask trả 404/405.
    if request.endpoint and not access.is_allowed(request.endpoint, claims.get("role")):
        return jsonify({"error": "Forbidden: Bạn không có quyền thực hiện thao tác này", "code": 403}), 403
    return None

def _valid_scalar(value):
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return -1e15 <= value <= 1e15          # NaN/Infinity cũng rơi vào đây
    if isinstance(value, str):
        try:
            value.encode('utf-8')
        except UnicodeEncodeError:
            return False
        return True
    return False


def _flat_objects(value):
    return value is None or (isinstance(value, list) and all(
        isinstance(e, dict) and all(_valid_scalar(v) for v in e.values()) for e in value))


@app.before_request
def validate_json_body():
    """Chặn sớm dạng dữ liệu gây 500: thân không phải object, trường lồng nhau, số vô lý.
    Danh sách chỉ được phép ở `Items` (object phẳng, riêng `Lots` là danh sách object phẳng),
    `Lots`, `Suppliers` (chuỗi) và `Steps` của /api/workflows (mỗi bước có `Approvers` là chuỗi)."""
    if request.method not in ('POST', 'PUT', 'PATCH') or not request.path.startswith('/api/'):
        return None
    body = request.get_json(silent=True)
    if body is None:
        return None
    bad = jsonify({'error': 'Dữ liệu gửi lên không hợp lệ', 'code': 400}), 400
    if not isinstance(body, dict):
        return bad
    for key, value in body.items():
        if key == 'Items' and value is not None:
            if not isinstance(value, list) or not all(
                    isinstance(e, dict) and all(_flat_objects(v) if k == 'Lots' else _valid_scalar(v)
                                                for k, v in e.items()) for e in value):
                return bad
        elif key == 'Lots' and value is not None:
            if not _flat_objects(value):
                return bad
        elif key == 'Steps' and request.path == '/api/workflows':
            if not isinstance(value, list) or not all(isinstance(e, dict) and all(
                    isinstance(v, list) and all(isinstance(n, str) and _valid_scalar(n) for n in v)
                    if k == 'Approvers' else _valid_scalar(v) for k, v in e.items()) for e in value):
                return bad
        elif key == 'Suppliers' and isinstance(value, list):
            if not all(isinstance(e, str) and _valid_scalar(e) for e in value):
                return bad
        elif not _valid_scalar(value):
            return bad
    return None


def admin_required():
    """Fail-closed admin authorization check (OWASP A10:2025).
    Any exception or missing/invalid claims strictly yields 403 Forbidden.
    """
    try:
        claims = get_jwt()
        if not claims or claims.get("role") != "admin":
            return jsonify({"error": "Forbidden: Yêu cầu quyền admin", "code": 403}), 403
    except Exception as e:
        app.logger.warning("Admin authorization exception (fail-closed): %s", str(e))
        return jsonify({"error": "Forbidden: Quyền truy cập bị từ chối", "code": 403}), 403
    return None


# ══════════════════════════════════════════════════════
#  B2B RBAC + SERIALIZATION + HELPERS (schema v2)
# ══════════════════════════════════════════════════════

ORG_ROLES = ('org_manager', 'org_staff')
ORG_ALL_ROLES = ('org_manager', 'org_staff', 'customer')


def role_required(*roles):
    """Fail-closed role check for B2B endpoints."""
    try:
        claims = get_jwt()
        if not claims or claims.get('role') not in roles:
            return jsonify({"error": "Forbidden: Bạn không có quyền thực hiện thao tác này", "code": 403}), 403
    except Exception as e:
        app.logger.warning("Role authorization exception (fail-closed): %s", str(e))
        return jsonify({"error": "Forbidden: Quyền truy cập bị từ chối", "code": 403}), 403
    return None


def current_identity():
    """Username (JWT subject) truncated to the audit column width."""
    return str(get_jwt().get('sub') or 'system').strip()[:50]


def claims_customer_code(claims):
    """Mã khách hàng (v2: tổ chức chính là customer) của người đang đăng nhập; admin => None."""
    if claims.get('role') in ORG_ROLES:
        return claims.get('organization_id')
    if claims.get('role') == 'customer':
        return claims.get('customer_id')
    return None


def _audit_actor(actor=None, role=None, org=None):
    """Lấy người thực hiện từ JWT hiện tại, nếu có (endpoint login không có JWT)."""
    if actor is None:
        try:
            claims = get_jwt()
            actor = claims.get('sub')
            role = role or claims.get('role')
            org = org or claims_customer_code(claims)
        except Exception:
            pass
    return (str(actor)[:50] if actor else None), role, org


def audit(cursor, action, entity_type=None, entity_id=None, from_status=None,
          to_status=None, detail=None, success=True, actor=None, role=None, org=None):
    """Ghi một sự kiện nghiệp vụ vào audit_log bằng CÙNG cursor/transaction với thao tác
    chính, nên commit/rollback đi cùng nhau. Lỗi ghi audit không được làm hỏng
    nghiệp vụ (câu lệnh lỗi trong MySQL chỉ rollback ở mức statement). `org` là mã khách hàng."""
    actor, role, org = _audit_actor(actor, role, org)
    try:
        cursor.execute("""
            INSERT INTO audit_log (actor_username, actor_role, customer_id, action, entity_type, entity_id,
                                   from_status, to_status, detail, ip_address, success)
            VALUES (%s, %s, (SELECT id FROM customer WHERE code=%s), %s, %s, %s, %s, %s, %s, %s, %s)
        """, (actor, role, org, action, entity_type, entity_id, from_status, to_status,
              (str(detail)[:500] if detail else None), (request.remote_addr or None), 1 if success else 0))
    except Exception as e:
        app.logger.error("Audit write failed for %s %s/%s: %s", action, entity_type, entity_id, e)


def audit_standalone(action, **kwargs):
    """Ghi audit bằng kết nối riêng (dùng cho login/logout hoặc sau khi đã rollback)."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        audit(cursor, action, **kwargs)
        conn.commit()
        cursor.close()
    except Exception as e:
        app.logger.error("Standalone audit failed for %s: %s", action, e)
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def json_safe(value):
    """Recursively convert Decimal/date/datetime for JSON responses."""
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def optional_date(value, field_name, not_before=None):
    """Ngày không bắt buộc: None/'' => None. `not_before` là chuỗi YYYY-MM-DD."""
    if value in (None, ''):
        return None
    text = parse_iso_date(value, field_name)
    if not_before and text < not_before:
        raise ValueError(f'{field_name} không được trước {not_before}')
    return text


def parse_iso_date(value, field_name='ngày'):
    text = str(value or '').strip()
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', text) or date.fromisoformat(text).year < 1900:
            raise ValueError
    except ValueError:
        raise ValueError(f'{field_name} không hợp lệ (YYYY-MM-DD)')
    return text


# ── Mã chứng từ ────────────────────────────────────────────────────────────
def next_code(cursor, doc_type, prefix):
    """Mã chứng từ tuần tự theo loại + năm: ORD-2026-000123. Một câu upsert duy nhất lấy luôn
    khóa độc quyền (INSERT IGNORE rồi UPDATE sẽ nâng khóa chia sẻ => deadlock khi đồng thời);
    phải gọi trong CÙNG transaction với INSERT chứng từ."""
    year = date.today().year
    cursor.execute(
        "INSERT INTO doc_sequence (doc_type, doc_year, next_value) VALUES (%s, %s, LAST_INSERT_ID(1)) "
        "ON DUPLICATE KEY UPDATE next_value = LAST_INSERT_ID(next_value + 1)",
        (doc_type, year),
    )
    cursor.execute("SELECT LAST_INSERT_ID() AS n")
    return "%s-%d-%06d" % (prefix, year, int(cursor.fetchone()['n']))


def is_system_code(code, prefix):
    """Mã do người dùng nhập có dạng mã hệ thống (PREFIX-YYYY-số) không. Cấm để không chiếm
    trước số của next_code. NFKC + strip vì collation coi ký tự toàn chiều/khoảng trắng cuối là trùng."""
    text = unicodedata.normalize('NFKC', str(code)).strip()
    return re.fullmatch(rf'{prefix}-\d{{4}}-\d+', text, re.IGNORECASE) is not None


def reserved_code_response(field, prefix):
    return jsonify({'error': f'{field} dạng {prefix}-YYYY-số dành riêng cho mã hệ thống tự sinh', 'code': 400}), 400


# ── Tra mã công khai -> khóa nội bộ ────────────────────────────────────────
_CODE_COLUMNS = {
    'customer': 'code', 'supplier': 'code', 'product': 'sku', 'warehouse': 'code',
    'app_user': 'username', 'sales_order': 'code', 'customer_purchase_request': 'code',
    'purchase_requisition': 'code', 'purchase_order': 'code', 'goods_receipt': 'code',
    'sales_return': 'code', 'stocktake_session': 'code',
}


def id_of(cursor, table, code, lock=False):
    """Trả về khóa số nội bộ của bản ghi có mã công khai `code`, hoặc None."""
    col = _CODE_COLUMNS[table]          # KeyError => lỗi lập trình, không phải input người dùng
    cursor.execute(f"SELECT id FROM {table} WHERE {col}=%s" + (" FOR UPDATE" if lock else ""), (code,))
    row = cursor.fetchone()
    return row['id'] if row else None


def user_id_by_username(cursor, username):
    return id_of(cursor, 'app_user', username)


def active_customer_id(cursor, code):
    """(id, lỗi) cho đường GHI chứng từ: khách đã xóa mềm hoặc ngừng hoạt động không được phát sinh mới."""
    cursor.execute("SELECT id, status, deleted_at FROM customer WHERE code=%s", (code,))
    row = cursor.fetchone()
    if not row or row.get('deleted_at'):
        return None, (jsonify({'error': 'Không tìm thấy khách hàng', 'code': 404}), 404)
    if (row.get('status') or 'Active') != 'Active':
        return None, (jsonify({'error': 'Khách hàng đã ngừng hoạt động', 'code': 409}), 409)
    return row['id'], None


def self_approval_response(creator_id, approver_id):
    """D3/K20: người tạo không tự duyệt. Trả response 403 nếu vi phạm, ngược lại None."""
    if creator_id and creator_id == approver_id:
        return jsonify({'error': 'Bạn không thể tự duyệt chứng từ do chính mình tạo. Cần một người khác duyệt.',
                        'code': 403, 'error_code': 'SELF_APPROVAL'}), 403
    return None


def reopen_source_cpr(cursor, cpr_id):
    """K17: đơn sinh từ CPR bị xóa/hủy/từ chối và không còn đơn hiệu lực => CPR về Approved."""
    if not cpr_id:
        return
    cursor.execute("SELECT 1 FROM sales_order WHERE source_cpr_id=%s AND status NOT IN ('Cancelled','Rejected') LIMIT 1",
                   (cpr_id,))
    if cursor.fetchone():
        return
    cursor.execute("UPDATE customer_purchase_request SET status='Approved', converted_at=NULL "
                   "WHERE id=%s AND status='Converted'", (cpr_id,))
    audit(cursor, 'CPR_REOPENED', entity_type='cpr', entity_id=str(cpr_id), from_status='Converted',
          to_status='Approved')


def find_org_customer_id(cursor, organization_id):
    """v2: tổ chức chính là customer nên mã tổ chức = mã khách hàng."""
    return organization_id if id_of(cursor, 'customer', organization_id) else None


# ── Sổ kho ─────────────────────────────────────────────────────────────────
def stock_change(cursor, product_id, warehouse_id, delta, movement_type, ref_type=None,
                 ref_id=None, note=None, user_id=None, lots=None):
    """Đổi tồn (id nội bộ) + ghi sổ kho trong cùng một bước. Khóa dòng số dư (SELECT ... FOR
    UPDATE), tạo mới nếu chưa có khi nhập. Ném ValueError nếu tồn sẽ âm hoặc thấp hơn phần
    đã giữ chỗ. Trả về dict(BalanceID, OldQuantity, NewQuantity, MovementID)."""
    delta = int(delta)
    if delta == 0:
        raise ValueError('Số lượng thay đổi phải khác 0')
    cursor.execute(
        "SELECT id, on_hand, reserved FROM stock_balance WHERE warehouse_id=%s AND product_id=%s FOR UPDATE",
        (warehouse_id, product_id),
    )
    row = cursor.fetchone()
    if row:
        balance_id, before, reserved = row['id'], int(row['on_hand']), int(row['reserved'])
    else:
        if delta < 0:
            raise ValueError('Tồn kho không đủ')
        cursor.execute(
            "INSERT INTO stock_balance (warehouse_id, product_id, on_hand) VALUES (%s, %s, 0)",
            (warehouse_id, product_id),
        )
        balance_id, before, reserved = cursor.lastrowid, 0, 0
    after = before + delta
    if after < 0:
        raise ValueError('Tồn kho không đủ')
    if after < reserved:
        raise ValueError(f'Tồn kho không đủ: đang giữ {reserved} cho đơn đã duyệt, không thể giảm xuống {after}')
    cursor.execute("UPDATE stock_balance SET on_hand=%s WHERE id=%s", (after, balance_id))
    cursor.execute("""
        INSERT INTO stock_movement (movement_type, warehouse_id, product_id, quantity_delta, quantity_after,
                                    reference_type, reference_id, note, created_by_user_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (movement_type, warehouse_id, product_id, delta, after, ref_type, ref_id,
          (str(note)[:255] if note else None), user_id))
    movement_id = cursor.lastrowid
    bins.apply(cursor, warehouse_id, product_id, delta, movement_id, movement_type, lots)
    return {'BalanceID': balance_id, 'OldQuantity': before, 'NewQuantity': after,
            'MovementID': movement_id}


def extract_whitelisted_fields(data: dict, allowed_fields: set, reject_extra: bool = True) -> tuple:
    """
    OWASP API3:2023 - Broken Object Property Level Authorization (Mass Assignment Defense).
    Extracts only whitelisted fields from incoming JSON payload.
    If reject_extra is True and any unexpected field is present, returns an error message.
    """
    if not isinstance(data, dict):
        return {}, "Dữ liệu payload phải là JSON object"

    extra_fields = set(data.keys()) - allowed_fields
    if extra_fields and reject_extra:
        return {}, f"Phát hiện trường không được phép (Mass Assignment): {', '.join(sorted(extra_fields))}"

    clean = {k: data[k] for k in allowed_fields if k in data}
    return clean, None


SUPPLIER_ALLOWED_UPDATE  = {'SupplierName', 'ContactNumber', 'Location', 'TaxCode', 'Email', 'Rating', 'OnTimeRate', 'SupplierID'}
PRODUCT_ALLOWED_UPDATE   = {'ProductName', 'Category', 'UnitPrice', 'SupplierID', 'Unit', 'Origin', 'ProductID',
                            'UnitCost'}
WAREHOUSE_ALLOWED_UPDATE = {'WarehouseName', 'Location', 'Capacity', 'ProvinceCode', 'WarehouseID'}
INVENTORY_ALLOWED_UPDATE = {'QuantityAvailable', 'ProductID', 'WarehouseID', 'InventoryID'}
CUSTOMER_ALLOWED_UPDATE  = {'CustomerName', 'ContactNumber', 'Address', 'TaxCode', 'CustomerType', 'CustomerID'}
ORDER_ALLOWED_UPDATE     = {'RequestedDate', 'OrderDate', 'Bill', 'CustomerID', 'ProductID', 'Quantity', 'InvoiceNumber', 'VatRate', 'VatAmount', 'PaymentMethod', 'OrderID'}
ORDER_ALLOWED_CREATE     = {'RequestedDate', 'OrderID', 'OrderDate', 'Bill', 'CustomerID', 'ProductID', 'Quantity', 'InvoiceNumber', 'VatRate', 'VatAmount', 'PaymentMethod', 'Status'}
RETURN_ALLOWED_CREATE    = {'OriginalOrderID', 'Quantity', 'Reason'}
ADJUST_REASONS           = {'Kiểm kê', 'Hàng hỏng', 'Nhập thêm', 'Xuất kho'}

# Mapping hiển thị (giữ nguyên hợp đồng JSON của v1)
PAYMENT_METHOD_TO_CODE = {'Tiền mặt': 'CASH', 'Chuyển khoản': 'BANK_TRANSFER', 'Ví điện tử': 'EWALLET'}
PAYMENT_CODE_TO_NAME = {v: k for k, v in PAYMENT_METHOD_TO_CODE.items()}
# v2 phân biệt Active/Locked/Disabled; API vẫn chỉ có Active/Inactive
USER_STATUS_SQL = "IF(u.status='Active','Active','Inactive')"
USER_STATUS_FROM_API = {'Active': 'Active', 'Inactive': 'Disabled'}
# Cột khách hàng theo tên trường của v1
CUSTOMER_COLS = """c.code AS CustomerID, c.name AS CustomerName, c.phone AS ContactNumber,
                   c.address AS Address, c.tax_code AS TaxCode, c.customer_type AS CustomerType,
                   c.email AS Email, IF(c.customer_type='Business', c.code, NULL) AS OrganizationID"""
# Cột "tổ chức" (một customer Business) theo tên trường của v1
ORG_COLS = """c.code AS OrganizationID, c.code AS OrganizationCode, c.name AS OrganizationName,
              c.tax_code AS TaxCode, 'OrganizationCustomer' AS OrganizationType, c.address AS Address,
              c.representative_name AS Representative, c.representative_phone AS RepresentativePhone,
              c.representative_email AS RepresentativeEmail, c.status AS Status,
              c.created_at AS CreatedAt, c.updated_at AS UpdatedAt, c.code AS CustomerID"""


# ══════════════════════════════════════════════════════
#  AUTH
# ══════════════════════════════════════════════════════

@app.route('/api/auth/login', methods=['POST'])
@limiter.limit("5 per minute")
def auth_login():
    d = request.get_json(silent=True) or {}
    username = str(d.get('username') or '').strip()
    password = str(d.get('password') or '')
    if not username or not password:
        return jsonify({'error': 'Thiếu username hoặc password', 'code': 400}), 400
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.id AS UserID, u.username AS Username, u.password_hash AS PasswordHash,
                   u.role_code AS Role, u.full_name AS FullName, u.status AS UStatus,
                   u.account_type AS AccountType,
                   c.code AS CustomerCode, c.name AS CustomerName,
                   IF(c.deleted_at IS NULL, c.status, 'Inactive') AS CustomerStatus,
                   s.code AS SupplierCode, s.name AS SupplierName,
                   IF(s.deleted_at IS NULL, s.status, 'Inactive') AS SupplierStatus
            FROM app_user u LEFT JOIN customer c ON c.id = u.customer_id
                 LEFT JOIN supplier s ON s.id = u.supplier_id
            WHERE u.username=%s AND u.deleted_at IS NULL
        """, (username,))
        u = cursor.fetchone()
        cursor.close()

        # Side-Channel Timing Attack mitigation:
        # Always run bcrypt comparison with dummy hash even if user doesn't exist
        target_hash = u['PasswordHash'].encode('utf-8') if (u and u.get('PasswordHash')) else DUMMY_BCRYPT_HASH.encode('utf-8')
        password_valid = check_password(password, target_hash)

        if not u or not password_valid:
            audit_standalone('LOGIN_FAILED', entity_type='user', entity_id=username[:40],
                             detail='Sai tên đăng nhập hoặc mật khẩu', success=False, actor=username)
            return jsonify({'error': 'Sai tên đăng nhập hoặc mật khẩu', 'code': 401}), 401
        if u['UStatus'] != 'Active':
            audit_standalone('LOGIN_BLOCKED', entity_type='user', entity_id=username[:40],
                             detail='Tài khoản bị vô hiệu hóa', success=False, actor=username, role=u.get('Role'))
            return jsonify({'error': 'Tài khoản đã bị vô hiệu hóa', 'code': 403}), 403

        if u['Role'] not in access.KNOWN_ROLES:
            audit_standalone('LOGIN_BLOCKED', entity_type='user', entity_id=username[:40],
                             detail='Vai trò không được hỗ trợ', success=False, actor=username, role=u.get('Role'))
            return jsonify({'error': 'Loại tài khoản này chưa được phép đăng nhập', 'code': 403}), 403
        if u['Role'] == 'customer' and (u.get('CustomerStatus') or 'Active') != 'Active':
            audit_standalone('LOGIN_BLOCKED', entity_type='user', entity_id=username[:40],
                             detail='Khách hàng ngừng hoạt động', success=False, actor=username, role=u.get('Role'))
            return jsonify({'error': 'Tài khoản khách hàng đã ngừng hoạt động', 'code': 403}), 403
        is_supplier = u['Role'] == 'supplier'
        if is_supplier and (not u.get('SupplierCode') or u.get('SupplierStatus') != 'Active'):
            audit_standalone('LOGIN_BLOCKED', entity_type='user', entity_id=username[:40],
                             detail='Nhà cung cấp ngừng hoạt động', success=False, actor=username, role=u.get('Role'))
            return jsonify({'error': 'Nhà cung cấp đã ngừng hoạt động', 'code': 403}), 403
        _rehash_if_needed(u['UserID'], password, u['PasswordHash'])
        is_org_role = u['Role'] in ORG_ROLES
        customer_code = u.get('CustomerCode')
        org = None
        if is_org_role:
            if not customer_code or (u.get('CustomerStatus') or 'Active') != 'Active':
                audit_standalone('LOGIN_BLOCKED', entity_type='user', entity_id=username[:40],
                                 detail='Tổ chức ngừng hoạt động', success=False, actor=username,
                                 role=u.get('Role'), org=customer_code)
                return jsonify({'error': 'Tổ chức của bạn đã ngừng hoạt động', 'code': 403}), 403
            org = {'OrganizationID': customer_code, 'OrganizationCode': customer_code,
                   'OrganizationName': u.get('CustomerName')}
        organization_id = customer_code if is_org_role else None
        audit_standalone('LOGIN_OK', entity_type='user', entity_id=username[:40], actor=username,
                         role=u.get('Role'), org=customer_code)

        token = create_access_token(
            identity=u['Username'],
            additional_claims={
                'role': u['Role'],
                'customer_id': customer_code,
                'organization_id': organization_id,
                'supplier_id': u.get('SupplierCode') if is_supplier else None,
                'full_name': u.get('FullName'),
            }
        )
        return jsonify({
            'access_token': token,
            'role': u['Role'],
            'customer_id': customer_code,
            'organization_id': organization_id,
            'full_name': u.get('FullName'),
            'organization': org,
            'supplier_id': u.get('SupplierCode') if is_supplier else None,
            'supplier_name': u.get('SupplierName') if is_supplier else None,
        })
    finally:
        conn.close()

@app.route('/api/auth/me', methods=['GET'])
@limiter.limit("60 per minute")
def auth_me():
    """Current profile + organization resolved from the database (not just claims)."""
    claims = get_jwt()
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(f"""
            SELECT u.id AS UserID, u.username AS Username, u.role_code AS Role,
                   c.code AS CustomerID,
                   IF(u.role_code IN ('org_manager','org_staff'), c.code, NULL) AS OrganizationID,
                   u.full_name AS FullName, u.position_title AS Position, u.email AS Email,
                   {USER_STATUS_SQL} AS Status, u.created_at AS CreatedAt,
                   c.code AS OrganizationCode, c.name AS OrganizationName, c.tax_code AS TaxCode,
                   c.representative_name AS Representative, c.status AS OrganizationStatus,
                   s.code AS SupplierID, s.name AS SupplierName
            FROM app_user u LEFT JOIN customer c ON c.id = u.customer_id
                 LEFT JOIN supplier s ON s.id = u.supplier_id
            WHERE u.username=%s AND u.deleted_at IS NULL
        """, (claims.get('sub'),))
        profile = cursor.fetchone()
        if not profile:
            return jsonify({'error': 'Không tìm thấy tài khoản', 'code': 404}), 404
        if profile['Role'] not in ORG_ROLES:
            for k in ('OrganizationCode', 'OrganizationName', 'TaxCode', 'Representative', 'OrganizationStatus'):
                profile[k] = None
        return jsonify(json_safe(profile))
    finally:
        cursor.close()
        conn.close()

@app.route('/api/auth/customer-login', methods=['POST'])
@limiter.limit("5 per minute")
def auth_customer_login():
    d = request.get_json(silent=True) or {}
    customer_id = str(d.get('customer_id') or '').strip()
    password = str(d.get('password') or '')
    if not customer_id or not password:
        return jsonify({'error': 'Thiếu mã khách hàng hoặc mật khẩu', 'code': 400}), 400
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.id AS UserID, u.username AS Username, u.password_hash AS PasswordHash,
                   u.status AS UStatus, c.code AS CustomerCode,
                   IF(c.deleted_at IS NULL, c.status, 'Inactive') AS CustomerStatus
            FROM app_user u JOIN customer c ON c.id = u.customer_id
            WHERE c.code=%s AND u.role_code='customer' AND u.deleted_at IS NULL
        """, (customer_id,))
        u = cursor.fetchone()

        # Side-Channel Timing Attack mitigation:
        # Always run bcrypt comparison with dummy hash even if user doesn't exist
        target_hash = u['PasswordHash'].encode('utf-8') if (u and u.get('PasswordHash')) else DUMMY_BCRYPT_HASH.encode('utf-8')
        password_valid = check_password(password, target_hash)

        if not u or not password_valid:
            cursor.close()
            audit_standalone('LOGIN_FAILED', entity_type='customer', entity_id=customer_id[:40],
                             detail='Sai mã khách hàng hoặc mật khẩu (cổng khách lẻ)', success=False,
                             actor=customer_id)
            return jsonify({'error': 'Mã khách hàng hoặc mật khẩu không đúng', 'code': 401}), 401
        if u['UStatus'] != 'Active':
            cursor.close()
            audit_standalone('LOGIN_BLOCKED', entity_type='customer', entity_id=customer_id[:40],
                             detail='Tài khoản bị vô hiệu hóa (cổng khách lẻ)', success=False,
                             actor=u.get('Username'), role='customer')
            return jsonify({'error': 'Tài khoản đã bị vô hiệu hóa', 'code': 403}), 403
        if (u.get('CustomerStatus') or 'Active') != 'Active':
            cursor.close()
            audit_standalone('LOGIN_BLOCKED', entity_type='customer', entity_id=customer_id[:40],
                             detail='Khách hàng ngừng hoạt động', success=False,
                             actor=u.get('Username'), role='customer')
            return jsonify({'error': 'Tài khoản khách hàng đã ngừng hoạt động', 'code': 403}), 403
        _rehash_if_needed(u['UserID'], password, u['PasswordHash'])
        cursor.execute(f"SELECT {CUSTOMER_COLS} FROM customer c WHERE c.code=%s", (u['CustomerCode'],))
        cust = cursor.fetchone()
        cursor.close()
        audit_standalone('LOGIN_OK', entity_type='customer', entity_id=customer_id[:40],
                         actor=u.get('Username'), role='customer')
        token = create_access_token(
            identity=u['Username'],
            additional_claims={'role': 'customer', 'customer_id': u['CustomerCode']}
        )
        return jsonify({'access_token': token, 'customer': cust})
    finally:
        conn.close()

@app.route('/api/auth/logout', methods=['POST'])
@limiter.limit("10 per minute")
def auth_logout():
    """Revoke current JWT by adding its unique jti to blacklist."""
    try:
        jwt_data = get_jwt()
        jti = jwt_data.get("jti")
        if not jti:
            return jsonify({'error': 'Token không hợp lệ hoặc thiếu jti', 'code': 400}), 400
        _BLACKLISTED_JTIS.add(jti)
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT IGNORE INTO revoked_token (jti, expires_at) VALUES (%s, %s)",
                       (jti, _jwt_expiry_utc(jwt_data)))
        audit(cursor, 'LOGOUT', entity_type='user', entity_id=str(jwt_data.get('sub'))[:40])
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({'message': 'Đăng xuất thành công. Token đã được thu hồi an toàn.'})
    except Exception as e:
        app.logger.error("Logout exception: %s", str(e))
        return jsonify({'error': 'Lỗi xử lý đăng xuất', 'code': 500}), 500


@app.route('/api/auth/change-password', methods=['POST'])
@limiter.limit("5 per minute")
def auth_change_password():
    """Tự đổi mật khẩu. Thu hồi token hiện tại và mọi token cấp TRƯỚC thời điểm đổi
    (so iat với app_user.password_changed_at), buộc đăng nhập lại."""
    claims = get_jwt()
    username = claims.get('sub')
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'current_password', 'new_password'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    current_password = str(clean.get('current_password') or '')
    new_password = str(clean.get('new_password') or '')
    if not current_password or not new_password:
        return jsonify({'error': 'Thiếu mật khẩu hiện tại hoặc mật khẩu mới', 'code': 400}), 400
    policy_err = validate_new_password(new_password, username=username, old_password=current_password)
    if policy_err:
        return jsonify({'error': policy_err, 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT password_hash AS PasswordHash FROM app_user WHERE username=%s FOR UPDATE", (username,))
        u = cursor.fetchone()
        target_hash = u['PasswordHash'].encode('utf-8') if (u and u.get('PasswordHash')) else DUMMY_BCRYPT_HASH.encode('utf-8')
        if not check_password(current_password, target_hash) or not u:
            conn.rollback()
            audit_standalone('PASSWORD_CHANGE_FAILED', entity_type='user', entity_id=str(username)[:40],
                             detail='Sai mật khẩu hiện tại', success=False)
            return jsonify({'error': 'Mật khẩu hiện tại không đúng', 'code': 403}), 403
        new_hash = hash_password(new_password)
        cursor.execute(
            "UPDATE app_user SET password_hash=%s, password_changed_at=UTC_TIMESTAMP() WHERE username=%s",
            (new_hash, username),
        )
        jti = claims.get('jti')
        if jti:
            _BLACKLISTED_JTIS.add(jti)
            cursor.execute("INSERT IGNORE INTO revoked_token (jti, expires_at) VALUES (%s, %s)",
                           (jti, _jwt_expiry_utc(claims)))
        audit(cursor, 'PASSWORD_CHANGED', entity_type='user', entity_id=str(username)[:40])
        conn.commit()
        invalidate_account_cache(username)
        return jsonify({'message': 'Đã đổi mật khẩu. Vui lòng đăng nhập lại.'})
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@app.route('/api/audit-logs', methods=['GET'])
@limiter.limit("30 per minute")
def get_audit_logs():
    """Tra cứu nhật ký (chỉ admin). Lọc: entity_type, entity_id, actor, action, limit<=500."""
    err = admin_required()
    if err: return err
    where, params = [], []
    for arg, col in (('entity_type', 'a.entity_type'), ('entity_id', 'a.entity_id'),
                     ('actor', 'a.actor_username'), ('action', 'a.action')):
        value = (request.args.get(arg) or '').strip()
        if value:
            where.append(f"{col}=%s")
            params.append(value[:50])
    try:
        limit = max(1, min(int(request.args.get('limit', 100)), 500))
    except ValueError:
        limit = 100
    sql = """
        SELECT a.id AS AuditID, a.event_time AS EventTime, a.actor_username AS Actor,
               a.actor_role AS ActorRole, c.code AS OrganizationID, a.action AS Action,
               a.entity_type AS EntityType, a.entity_id AS EntityID, a.from_status AS FromStatus,
               a.to_status AS ToStatus, a.detail AS Detail, a.ip_address AS IPAddress,
               a.success AS Success
        FROM audit_log a LEFT JOIN customer c ON c.id = a.customer_id
    """
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY a.id DESC LIMIT %s"
    params.append(limit)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(sql, tuple(params))
        return jsonify(json_safe(cursor.fetchall()))
    finally:
        cursor.close()
        conn.close()

# ══════════════════════════════════════════════════════
#  TÀI KHOẢN DO ADMIN CẤP (K07)
# ══════════════════════════════════════════════════════

USERNAME_RE = r'[A-Za-z0-9._-]{3,50}'


@app.route('/api/admin/users', methods=['GET'])
@limiter.limit("30 per minute")
def admin_list_users():
    err = admin_required()
    if err: return err
    where, params = ["u.deleted_at IS NULL"], []
    for arg, col in (('customer_id', 'c.code'), ('role', 'u.role_code')):
        value = (request.args.get(arg) or '').strip()
        if value:
            where.append(f"{col}=%s")
            params.append(value)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(f"""
            SELECT u.id AS UserID, u.username AS Username, u.role_code AS Role, u.full_name AS FullName,
                   u.position_title AS Position, u.email AS Email, {USER_STATUS_SQL} AS Status,
                   c.code AS CustomerID, c.name AS CustomerName, u.created_at AS CreatedAt,
                   s.code AS SupplierID, s.name AS SupplierName
            FROM app_user u LEFT JOIN customer c ON c.id = u.customer_id
                 LEFT JOIN supplier s ON s.id = u.supplier_id
            WHERE {' AND '.join(where)} ORDER BY u.id
        """, tuple(params))
        return jsonify(json_safe(cursor.fetchall()))
    finally:
        cursor.close()
        conn.close()


@app.route('/api/admin/users', methods=['POST'])
@limiter.limit("20 per minute")
def admin_create_user():
    err = admin_required()
    if err: return err
    clean, err_msg = extract_whitelisted_fields(
        request.get_json(silent=True) or {},
        {'Username', 'Password', 'FullName', 'Role', 'CustomerID', 'SupplierID', 'Position', 'Email'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    username = str(clean.get('Username') or '').strip()
    password = str(clean.get('Password') or '')
    full_name = str(clean.get('FullName') or '').strip()
    role = clean.get('Role')
    customer_code = str(clean.get('CustomerID') or '').strip()
    supplier_code = str(clean.get('SupplierID') or '').strip()
    if not username or not password or not full_name or not role:
        return jsonify({'error': 'Thiếu Username, Password, FullName hoặc Role', 'code': 400}), 400
    if not re.fullmatch(USERNAME_RE, username):
        return jsonify({'error': 'Username chỉ gồm chữ, số, ., _, - (3-50 ký tự)', 'code': 400}), 400
    if role not in ('admin', 'supplier') + ORG_ALL_ROLES:
        return jsonify({'error': 'Role không hợp lệ (admin/org_manager/org_staff/customer/supplier)',
                        'code': 400}), 400
    if bool(customer_code) != (role in ORG_ALL_ROLES) or bool(supplier_code) != (role == 'supplier'):
        return jsonify({'error': 'Vai trò khách hàng cần CustomerID, nhà cung cấp cần SupplierID, admin không gắn mã nào',
                        'code': 400}), 400
    policy_err = validate_new_password(password, username=username)
    if policy_err:
        return jsonify({'error': policy_err, 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        customer_pk = None
        if customer_code:
            cursor.execute("SELECT id, status, deleted_at, customer_type FROM customer WHERE code=%s FOR UPDATE",
                           (customer_code,))
            cust = cursor.fetchone()
            if not cust or cust.get('deleted_at'):
                conn.rollback()
                return jsonify({'error': 'Không tìm thấy khách hàng', 'code': 404}), 404
            if cust['status'] != 'Active':
                conn.rollback()
                return jsonify({'error': 'Khách hàng đã ngừng hoạt động', 'code': 409}), 409
            expected = 'Individual' if role == 'customer' else 'Business'
            if cust['customer_type'] != expected:
                conn.rollback()
                return jsonify({'error': f'Vai trò {role} chỉ dành cho khách hàng loại {expected}', 'code': 409}), 409
            if role == 'customer':
                # cổng khách lẻ đăng nhập bằng mã khách hàng nên chỉ được một tài khoản
                cursor.execute("SELECT 1 FROM app_user WHERE customer_id=%s AND role_code='customer' "
                               "AND deleted_at IS NULL LIMIT 1", (cust['id'],))
                if cursor.fetchone():
                    conn.rollback()
                    return jsonify({'error': 'Khách hàng này đã có tài khoản', 'code': 409}), 409
            customer_pk = cust['id']
        supplier_pk = None
        if supplier_code:
            cursor.execute("SELECT id, status, deleted_at FROM supplier WHERE code=%s FOR UPDATE", (supplier_code,))
            sup = cursor.fetchone()
            if not sup or sup.get('deleted_at'):
                conn.rollback()
                return jsonify({'error': 'Không tìm thấy nhà cung cấp', 'code': 404}), 404
            if sup['status'] != 'Active':
                conn.rollback()
                return jsonify({'error': 'Nhà cung cấp đã ngừng hoạt động', 'code': 409}), 409
            supplier_pk = sup['id']
        cursor.execute("SELECT 1 FROM app_user WHERE username=%s", (username,))
        if cursor.fetchone():
            conn.rollback()
            return jsonify({'error': 'Username đã tồn tại', 'code': 409}), 409
        cursor.execute("""
            INSERT INTO app_user (username, password_hash, account_type, role_code, customer_id, supplier_id,
                                  full_name, position_title, email, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Active')
        """, (username, hash_password(password),
              {'admin': 'internal', 'supplier': 'supplier'}.get(role, 'customer'), role,
              customer_pk, supplier_pk, full_name, clean.get('Position'), clean.get('Email')))
        audit(cursor, 'USER_CREATED', entity_type='user', entity_id=username[:40], to_status='Active',
              detail=f'Role={role} Customer={customer_code or "-"} Supplier={supplier_code or "-"}')
        conn.commit()
        return jsonify({'message': 'Đã tạo tài khoản', 'Username': username, 'Role': role}), 201
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@app.route('/api/admin/users/<username>', methods=['PUT'])
@limiter.limit("20 per minute")
def admin_update_user(username):
    err = admin_required()
    if err: return err
    clean, err_msg = extract_whitelisted_fields(
        request.get_json(silent=True) or {}, {'FullName', 'Position', 'Email', 'Status', 'Password'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if 'Status' in clean and clean['Status'] not in ('Active', 'Inactive'):
        return jsonify({'error': 'Status không hợp lệ', 'code': 400}), 400
    if 'FullName' in clean and not str(clean['FullName'] or '').strip():
        return jsonify({'error': 'FullName không được trống', 'code': 400}), 400
    password = str(clean.get('Password') or '')
    is_self = username.lower() == str(get_jwt().get('sub')).lower()
    if is_self and ('Status' in clean or password):
        return jsonify({'error': 'Không thể tự đổi trạng thái; đổi mật khẩu bằng chức năng riêng', 'code': 403}), 403
    if password:
        policy_err = validate_new_password(password, username=username)
        if policy_err:
            return jsonify({'error': policy_err, 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute("SELECT id, role_code, username FROM app_user WHERE username=%s AND deleted_at IS NULL "
                       "FOR UPDATE", (username,))
        target = cursor.fetchone()
        if not target:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy tài khoản', 'code': 404}), 404
        # Đặt lại mật khẩu admin khác = đăng nhập thay người đó để tự duyệt (phá D3)
        if password and target['role_code'] == 'admin':
            conn.rollback()
            return jsonify({'error': 'Không được đặt lại mật khẩu của quản trị viên khác', 'code': 403}), 403
        sets, params = [], []
        for field, col in (('FullName', 'full_name'), ('Position', 'position_title'), ('Email', 'email')):
            if field in clean:
                sets.append(f"{col}=%s")
                params.append(clean[field])
        if 'Status' in clean:
            sets.append("status=%s")
            params.append(USER_STATUS_FROM_API[clean['Status']])
        if password:
            sets.append("password_hash=%s")
            params.append(hash_password(password))
            sets.append("password_changed_at=UTC_TIMESTAMP()")
        if not sets:
            conn.rollback()
            return jsonify({'error': 'Không có trường hợp lệ để cập nhật', 'code': 400}), 400
        params.append(target['id'])
        cursor.execute(f"UPDATE app_user SET {', '.join(sets)} WHERE id=%s", tuple(params))
        audit(cursor, 'USER_UPDATED', entity_type='user', entity_id=username[:40], to_status=clean.get('Status'),
              detail='Fields: ' + ', '.join(sorted(k for k in clean if k != 'Password' or password)))
        conn.commit()
        invalidate_account_cache()
        return jsonify({'message': 'Đã cập nhật tài khoản'})
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


# ══════════════════════════════════════════════════════
#  ORGANIZATIONS & MEMBERS (B2B) — v2: tổ chức = customer loại Business
# ══════════════════════════════════════════════════════

ORG_FIELDS = {'OrganizationCode', 'OrganizationName', 'TaxCode', 'OrganizationType',
              'Address', 'Representative', 'RepresentativePhone', 'RepresentativeEmail', 'Status'}
ORG_TYPES = {'OrganizationCustomer', 'Supplier', 'Central'}
# cột v2 tương ứng với trường API (OrganizationCode/OrganizationType không còn cột riêng)
ORG_UPDATE_COLUMNS = {'OrganizationName': 'name', 'TaxCode': 'tax_code', 'Address': 'address',
                      'Representative': 'representative_name',
                      'RepresentativePhone': 'representative_phone',
                      'RepresentativeEmail': 'representative_email', 'Status': 'status'}


@app.route('/api/organizations', methods=['GET'])
@limiter.limit("30 per minute")
def get_organizations():
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"""
        SELECT {ORG_COLS},
               (SELECT COUNT(*) FROM app_user u WHERE u.customer_id=c.id AND u.role_code IN ('org_manager','org_staff')
                  AND u.deleted_at IS NULL) AS MemberCount,
               (SELECT COUNT(*) FROM customer_purchase_request r WHERE r.customer_id=c.id) AS CPRCount
        FROM customer c
        WHERE c.customer_type='Business' AND c.deleted_at IS NULL
        ORDER BY c.code
    """)
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))


@app.route('/api/organizations', methods=['POST'])
@limiter.limit("10 per minute")
def add_organization():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, ORG_FIELDS | {'OrganizationID', 'CustomerID'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    name = str(clean.get('OrganizationName') or '').strip()
    if not name:
        return jsonify({'error': 'Thiếu OrganizationName', 'code': 400}), 400
    org_type = clean.get('OrganizationType') or 'OrganizationCustomer'
    if org_type not in ORG_TYPES:
        return jsonify({'error': 'OrganizationType không hợp lệ', 'code': 400}), 400
    status = clean.get('Status') or 'Active'
    if status not in ('Active', 'Inactive'):
        return jsonify({'error': 'Status không hợp lệ', 'code': 400}), 400
    link_code = str(clean.get('CustomerID') or '').strip() or None
    manual_code = str(clean.get('OrganizationID') or clean.get('OrganizationCode') or '').strip()
    # D7: mã tổ chức do hệ thống sinh (hoặc bằng mã khách hàng được nâng cấp)
    if manual_code and manual_code != link_code:
        return jsonify({'error': 'Không được tự đặt mã tổ chức; để trống để hệ thống sinh', 'code': 400,
                        'error_code': 'CLIENT_CODE_NOT_ALLOWED'}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        if link_code:
            # nâng một khách hàng sẵn có thành tổ chức: mã tổ chức = mã khách hàng
            cursor.execute("SELECT id FROM customer WHERE code=%s AND deleted_at IS NULL FOR UPDATE", (link_code,))
            if not cursor.fetchone():
                conn.rollback()
                return jsonify({'error': 'Không tìm thấy customer để liên kết', 'code': 404}), 404
            # K15: trường bỏ trống giữ nguyên giá trị đang có
            sets, params = ["customer_type='Business'"], []
            for field, col in ORG_UPDATE_COLUMNS.items():
                if clean.get(field) not in (None, ''):
                    sets.append(f"{col}=%s")
                    params.append(clean[field])
            cursor.execute(f"UPDATE customer SET {', '.join(sets)} WHERE code=%s", (*params, link_code))
            org_id = link_code
        else:
            org_id = next_code(cursor, 'ORG', 'ORG')
            cursor.execute("""
                INSERT INTO customer (code, name, customer_type, tax_code, address, representative_name,
                                      representative_phone, representative_email, status)
                VALUES (%s, %s, 'Business', %s, %s, %s, %s, %s, %s)
            """, (org_id, name, clean.get('TaxCode'), clean.get('Address'), clean.get('Representative'),
                  clean.get('RepresentativePhone'), clean.get('RepresentativeEmail'), status))
        audit(cursor, 'ORG_CREATED', entity_type='organization', entity_id=str(org_id)[:40])
        conn.commit()
        return jsonify({'message': 'Đã tạo tổ chức', 'OrganizationID': org_id}), 201
    except IntegrityError as e:
        if conn: conn.rollback()
        if e.errno == errorcode.ER_DUP_ENTRY:
            return jsonify({'error': 'Mã tổ chức hoặc mã số thuế đã tồn tại', 'code': 409}), 409
        raise
    except Exception:
        if conn: conn.rollback()
        raise
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@app.route('/api/organizations/me', methods=['GET'])
@limiter.limit("30 per minute")
def get_my_organization():
    err = role_required(*ORG_ROLES)
    if err: return err
    org_id = get_jwt().get('organization_id')
    if not org_id:
        return jsonify({'error': 'Tài khoản chưa thuộc tổ chức nào', 'code': 403}), 403
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"""
        SELECT {ORG_COLS},
               (SELECT COUNT(*) FROM app_user u WHERE u.customer_id=c.id AND u.role_code IN ('org_manager','org_staff')
                  AND u.deleted_at IS NULL) AS MemberCount
        FROM customer c WHERE c.code=%s AND c.deleted_at IS NULL
    """, (org_id,))
    org = cursor.fetchone()
    cursor.close(); conn.close()
    if not org:
        return jsonify({'error': 'Không tìm thấy tổ chức', 'code': 404}), 404
    return jsonify(json_safe(org))


@app.route('/api/organizations/<oid>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_organization(oid):
    claims = get_jwt()
    role = claims.get('role')
    if role == 'admin':
        allowed = ORG_FIELDS
    elif role == 'org_manager' and claims.get('organization_id') == oid:
        allowed = {'Address', 'Representative', 'RepresentativePhone', 'RepresentativeEmail'}
    else:
        return jsonify({'error': 'Forbidden: Không có quyền sửa tổ chức này', 'code': 403}), 403

    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, allowed)
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if not clean:
        return jsonify({'error': 'Không có trường hợp lệ để cập nhật', 'code': 400}), 400
    if 'OrganizationType' in clean and clean['OrganizationType'] not in ORG_TYPES:
        return jsonify({'error': 'OrganizationType không hợp lệ', 'code': 400}), 400
    if 'Status' in clean and clean['Status'] not in ('Active', 'Inactive'):
        return jsonify({'error': 'Status không hợp lệ', 'code': 400}), 400
    if 'OrganizationCode' in clean and str(clean['OrganizationCode']) != oid:
        return jsonify({'error': 'Không thể đổi mã tổ chức (mã khách hàng là khóa công khai)', 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM customer WHERE code=%s AND customer_type='Business' AND deleted_at IS NULL "
                       "FOR UPDATE", (oid,))
        if not cursor.fetchone():
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy tổ chức', 'code': 404}), 404
        sets, params = [], []
        for field, col in ORG_UPDATE_COLUMNS.items():
            if field in clean:
                sets.append(f"{col}=%s")
                params.append(clean[field])
        if not sets:   # chỉ gửi OrganizationCode/OrganizationType (không còn cột riêng): không có gì để đổi
            conn.rollback()
            return jsonify({'message': 'Đã cập nhật tổ chức'})
        params.append(oid)
        cursor.execute(f"UPDATE customer SET {', '.join(sets)} WHERE code=%s", tuple(params))
        audit(cursor, 'ORG_UPDATED', entity_type='organization', entity_id=str(oid)[:40])
        conn.commit()
        invalidate_account_cache()
        return jsonify({'message': 'Đã cập nhật tổ chức'})
    except IntegrityError as e:
        conn.rollback()
        if e.errno == errorcode.ER_DUP_ENTRY:
            return jsonify({'error': 'Mã tổ chức hoặc mã số thuế đã tồn tại', 'code': 409}), 409
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()


@app.route('/api/organizations/members', methods=['GET'])
@limiter.limit("30 per minute")
def get_org_members():
    err = role_required(*ORG_ROLES)
    if err: return err
    org_id = get_jwt().get('organization_id')
    if not org_id:
        return jsonify({'error': 'Tài khoản chưa thuộc tổ chức nào', 'code': 403}), 403
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"""
        SELECT u.id AS UserID, u.username AS Username, u.role_code AS Role, u.full_name AS FullName,
               u.position_title AS Position, u.email AS Email, {USER_STATUS_SQL} AS Status,
               u.created_at AS CreatedAt
        FROM app_user u JOIN customer c ON c.id = u.customer_id
        WHERE c.code=%s AND u.role_code IN ('org_manager','org_staff') AND u.deleted_at IS NULL
        ORDER BY u.id
    """, (org_id,))
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))


@app.route('/api/organizations/members', methods=['POST'])
@limiter.limit("10 per minute")
def add_org_member():
    err = role_required('org_manager')
    if err: return err
    claims = get_jwt()
    org_id = claims.get('organization_id')
    if not org_id:
        return jsonify({'error': 'Tài khoản chưa thuộc tổ chức nào', 'code': 403}), 403

    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(
        d, {'Username', 'Password', 'FullName', 'Position', 'Email'}
    )
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    username = str(clean.get('Username') or '').strip()
    password = str(clean.get('Password') or '')
    full_name = str(clean.get('FullName') or '').strip()
    if not username or not password or not full_name:
        return jsonify({'error': 'Thiếu Username, Password hoặc FullName', 'code': 400}), 400
    if not re.fullmatch(r'[A-Za-z0-9._-]{3,50}', username):
        return jsonify({'error': 'Username chỉ gồm chữ, số, ., _, - (3-50 ký tự)', 'code': 400}), 400
    policy_err = validate_new_password(password, username=username)
    if policy_err:
        return jsonify({'error': policy_err, 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id, status FROM customer WHERE code=%s AND deleted_at IS NULL", (org_id,))
        org = cursor.fetchone()
        if not org or org['status'] != 'Active':
            return jsonify({'error': 'Tổ chức không tồn tại hoặc đã ngừng hoạt động', 'code': 409}), 409
        cursor.execute("SELECT 1 FROM app_user WHERE username=%s", (username,))
        if cursor.fetchone():
            return jsonify({'error': 'Username đã tồn tại', 'code': 409}), 409
        password_hash = hash_password(password)
        cursor.execute("""
            INSERT INTO app_user (username, password_hash, account_type, role_code, customer_id,
                                  full_name, position_title, email, status)
            VALUES (%s, %s, 'customer', 'org_staff', %s, %s, %s, %s, 'Active')
        """, (username, password_hash, org['id'], full_name, clean.get('Position'), clean.get('Email')))
        audit(cursor, 'ORG_MEMBER_ADDED', entity_type='user', entity_id=username[:40],
              to_status='Active', detail='Role=org_staff')
        conn.commit()
        return jsonify({'message': 'Đã thêm thành viên', 'Username': username, 'Role': 'org_staff'}), 201
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()


@app.route('/api/organizations/members/<username>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_org_member(username):
    err = role_required('org_manager')
    if err: return err
    claims = get_jwt()
    org_id = claims.get('organization_id')
    if not org_id:
        return jsonify({'error': 'Tài khoản chưa thuộc tổ chức nào', 'code': 403}), 403

    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(
        d, {'FullName', 'Position', 'Email', 'Status', 'Password'}
    )
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if not clean:
        return jsonify({'error': 'Không có trường hợp lệ để cập nhật', 'code': 400}), 400
    if 'Status' in clean and clean['Status'] not in ('Active', 'Inactive'):
        return jsonify({'error': 'Status không hợp lệ', 'code': 400}), 400
    if username == claims.get('sub') and clean.get('Status') == 'Inactive':
        return jsonify({'error': 'Không thể tự vô hiệu hóa tài khoản của chính mình', 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT u.id AS UserID, u.role_code AS Role FROM app_user u JOIN customer c ON c.id = u.customer_id
            WHERE u.username=%s AND c.code=%s AND u.role_code IN ('org_manager','org_staff')
              AND u.deleted_at IS NULL FOR UPDATE
        """, (username, org_id))
        target = cursor.fetchone()
        if not target:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy thành viên trong tổ chức', 'code': 404}), 404
        # org_manager chỉ được quản trị org_staff. Không được đổi mật khẩu/khóa một
        # manager khác (chiếm quyền đồng cấp). Với chính mình: chỉ sửa hồ sơ.
        is_self = username == claims.get('sub')
        if target['Role'] != 'org_staff' and not is_self:
            conn.rollback()
            return jsonify({'error': 'Forbidden: Chỉ được quản lý tài khoản nhân viên (org_staff)', 'code': 403}), 403
        if is_self and ('Status' in clean or 'Password' in clean):
            conn.rollback()
            return jsonify({'error': 'Dùng chức năng đổi mật khẩu riêng; không thể tự đổi trạng thái', 'code': 403}), 403
        sets, params = [], []
        for field, col in (('FullName', 'full_name'), ('Position', 'position_title'), ('Email', 'email')):
            if field in clean:
                sets.append(f"{col}=%s")
                params.append(clean[field])
        if 'Status' in clean:
            sets.append("status=%s")
            params.append(USER_STATUS_FROM_API[clean['Status']])
        if clean.get('Password'):
            policy_err = validate_new_password(str(clean['Password']), username=username)
            if policy_err:
                conn.rollback()
                return jsonify({'error': policy_err, 'code': 400}), 400
            sets.append("password_hash=%s")
            params.append(hash_password(str(clean['Password'])))
            sets.append("password_changed_at=UTC_TIMESTAMP()")
        if not sets:
            conn.rollback()
            return jsonify({'error': 'Không có trường hợp lệ để cập nhật', 'code': 400}), 400
        params.append(target['UserID'])
        cursor.execute(f"UPDATE app_user SET {', '.join(sets)} WHERE id=%s", tuple(params))
        changed_fields = [f for f in ('FullName', 'Position', 'Email', 'Status') if f in clean]
        if clean.get('Password'):
            changed_fields.append('Password')
        audit(cursor, 'ORG_MEMBER_UPDATED', entity_type='user', entity_id=username[:40],
              to_status=clean.get('Status'), detail='Fields: ' + ', '.join(changed_fields))
        conn.commit()
        invalidate_account_cache(username)
        return jsonify({'message': 'Đã cập nhật thành viên'})
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()


# ══════════════════════════════════════════════════════
#  CUSTOMER PURCHASE REQUESTS (CPR → SO)
# ══════════════════════════════════════════════════════

def cpr_visibility_filter(claims, alias='cu'):
    """Return (SQL fragment, params) enforcing CPR visibility by role. `alias` = bảng customer."""
    if claims.get('role') == 'admin':
        return None, ()
    return f"{alias}.code=%s", (claims_customer_code(claims),)


CPR_SELECT = """
    SELECT r.code AS CPRID, cu.code AS OrganizationID, cu.code AS CustomerID,
           r.requested_by_user_id AS RequestedByUserID,
           COALESCE(ru.full_name, ru.username) AS RequestedByName,
           r.status AS Status, r.note AS Note, r.reject_reason AS RejectReason,
           r.requested_date AS RequestedDate,
           (SELECT COALESCE(SUM(i.est_line_amount), 0) FROM customer_purchase_request_item i
             WHERE i.cpr_id=r.id) AS TotalEstimated,
           au.username AS ApprovedByName, r.approved_at AS ApprovedAt, r.converted_at AS ConvertedAt,
           r.created_at AS CreatedAt, r.updated_at AS UpdatedAt,
           cu.name AS OrganizationName, cu.name AS CustomerName
"""
CPR_FROM = """
    FROM customer_purchase_request r
    JOIN customer cu ON cu.id = r.customer_id
    LEFT JOIN app_user ru ON ru.id = r.requested_by_user_id
    LEFT JOIN app_user au ON au.id = r.approved_by_user_id
"""


def load_cpr_items(cursor, cpr_code):
    cursor.execute("""
        SELECT r.code AS CPRID, i.line_no AS LineNo, p.sku AS ProductID, i.quantity AS Quantity,
               i.est_unit_price AS UnitPrice, p.name AS ProductName, u.code AS Unit,
               pc.name AS Category
        FROM customer_purchase_request_item i
        JOIN customer_purchase_request r ON r.id = i.cpr_id
        JOIN product p ON p.id = i.product_id
        JOIN unit_of_measure u ON u.id = p.uom_id
        LEFT JOIN product_category pc ON pc.id = p.category_id
        WHERE r.code=%s ORDER BY i.line_no
    """, (cpr_code,))
    return cursor.fetchall()


@app.route('/api/customer-purchase-requests', methods=['GET'])
@limiter.limit("30 per minute")
def get_customer_purchase_requests():
    claims = get_jwt()
    if claims.get('role') not in ('admin',) + ORG_ALL_ROLES:
        return jsonify({'error': 'Forbidden: Không có quyền xem yêu cầu mua', 'code': 403}), 403
    where, params = cpr_visibility_filter(claims)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    sql = CPR_SELECT + """,
           (SELECT COUNT(*) FROM customer_purchase_request_item i WHERE i.cpr_id=r.id) AS ItemCount,
           (SELECT COALESCE(SUM(i.quantity),0) FROM customer_purchase_request_item i WHERE i.cpr_id=r.id) AS TotalQuantity
    """ + CPR_FROM
    if where:
        sql += " WHERE " + where
    sql += " ORDER BY r.created_at DESC, r.id DESC"
    cursor.execute(sql, params)
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))


@app.route('/api/customer-purchase-requests', methods=['POST'])
@limiter.limit("10 per minute")
def add_customer_purchase_request():
    claims = get_jwt()
    role = claims.get('role')
    if role not in ORG_ALL_ROLES:
        return jsonify({'error': 'Forbidden: Quyền tạo yêu cầu mua thuộc tài khoản tổ chức/khách hàng', 'code': 403}), 403

    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'Note', 'Items', 'ProductID', 'Quantity', 'RequestedDate'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    note = str(clean.get('Note') or '').strip()[:500] or None
    try:
        requested_date = optional_date(clean.get('RequestedDate'), 'RequestedDate', date.today().isoformat())
    except ValueError as e:
        return jsonify({'error': str(e), 'code': 400}), 400

    raw_items = clean.get('Items')
    if raw_items is None:
        raw_items = [{'ProductID': clean.get('ProductID'), 'Quantity': clean.get('Quantity')}]
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 50:
        return jsonify({'error': 'Items phải là danh sách 1-50 dòng hàng', 'code': 400}), 400

    items = []
    seen_products = set()
    for line_no, entry in enumerate(raw_items, start=1):
        if not isinstance(entry, dict):
            return jsonify({'error': f'Dòng hàng {line_no} không hợp lệ', 'code': 400}), 400
        product_id = str(entry.get('ProductID') or '').strip()
        try:
            quantity = parse_int(entry.get('Quantity'))
        except (TypeError, ValueError):
            return jsonify({'error': f'Quantity không hợp lệ ở dòng {line_no}', 'code': 400}), 400
        if not product_id:
            return jsonify({'error': f'Thiếu ProductID ở dòng {line_no}', 'code': 400}), 400
        if quantity < 1:
            return jsonify({'error': f'Quantity phải lớn hơn 0 ở dòng {line_no}', 'code': 400}), 400
        if product_id in seen_products:
            return jsonify({'error': f'Sản phẩm {product_id} bị lặp trong yêu cầu', 'code': 400}), 400
        seen_products.add(product_id)
        items.append({'ProductID': product_id, 'Quantity': quantity})

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)

        customer_code = claims_customer_code(claims)
        if not customer_code:
            conn.rollback()
            if role in ORG_ROLES:
                return jsonify({'error': 'Tài khoản chưa thuộc tổ chức nào', 'code': 403}), 403
            return jsonify({'error': 'Không tìm thấy hồ sơ khách hàng', 'code': 404}), 404
        cursor.execute("SELECT id, customer_type FROM customer WHERE code=%s AND deleted_at IS NULL", (customer_code,))
        cust = cursor.fetchone()
        if not cust:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy hồ sơ khách hàng', 'code': 404}), 404
        if cust['customer_type'] != 'Business':
            conn.rollback()
            return jsonify({'error': 'Tài khoản khách hàng chưa thuộc tổ chức doanh nghiệp', 'code': 409}), 409
        customer_pk = cust['id']

        total_estimated = Decimal('0.00')
        prepared = []
        for item in items:
            cursor.execute("SELECT id, list_price FROM product WHERE sku=%s AND deleted_at IS NULL", (item['ProductID'],))
            product = cursor.fetchone()
            if not product:
                conn.rollback()
                return jsonify({'error': f'Sản phẩm {item["ProductID"]} không tồn tại', 'code': 400}), 400
            unit_price = to_money(product['list_price'] or 0, 'Đơn giá')
            total_estimated += calc_line_bill(unit_price, item['Quantity'])
            prepared.append((product['id'], item['Quantity'], unit_price))

        # Duyệt nội bộ (B2B_UPGRADE_PLAN §3.2): yêu cầu do nhân viên (org_staff) tạo ở trạng thái
        # Draft, chờ org_manager duyệt nội bộ rồi mới gửi (Submitted) cho quản trị viên trung tâm.
        # Manager và khách lẻ chính là người có thẩm quyền nên gửi thẳng (Submitted).
        initial_status = 'Draft' if role == 'org_staff' else 'Submitted'

        cpr_code = next_code(cursor, 'CPR', 'CPR')
        requested_by_user_id = user_id_by_username(cursor, claims.get('sub'))
        cursor.execute("""
            INSERT INTO customer_purchase_request
                (code, customer_id, requested_by_user_id, status, note, requested_date)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (cpr_code, customer_pk, requested_by_user_id, initial_status, note, requested_date))
        cpr_pk = cursor.lastrowid
        for line_no, (product_pk, quantity, unit_price) in enumerate(prepared, start=1):
            cursor.execute("""
                INSERT INTO customer_purchase_request_item
                    (cpr_id, line_no, product_id, quantity, est_unit_price)
                VALUES (%s, %s, %s, %s, %s)
            """, (cpr_pk, line_no, product_pk, quantity, unit_price))
        audit(cursor, 'CPR_CREATED', entity_type='cpr', entity_id=cpr_code, to_status=initial_status,
              detail=f'Items={len(prepared)} Total={total_estimated}')
        conn.commit()
        return jsonify({
            'message': ('Đã tạo yêu cầu, chờ quản lý tổ chức duyệt nội bộ' if initial_status == 'Draft'
                        else 'Đã gửi yêu cầu mua hàng'),
            'CPRID': cpr_code,
            'Status': initial_status,
            'TotalEstimated': float(total_estimated),
            'ItemCount': len(prepared),
        }), 201
    except Exception:
        if conn: conn.rollback()
        raise
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@app.route('/api/customer-purchase-requests/<cprid>', methods=['GET'])
@limiter.limit("30 per minute")
def get_customer_purchase_request(cprid):
    claims = get_jwt()
    if claims.get('role') not in ('admin',) + ORG_ALL_ROLES:
        return jsonify({'error': 'Forbidden: Không có quyền xem yêu cầu mua', 'code': 403}), 403
    where, params = cpr_visibility_filter(claims)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    sql = CPR_SELECT + """,
           cu.code AS OrganizationCode, cu.phone AS ContactNumber, cu.address AS Address
    """ + CPR_FROM + " WHERE r.code=%s"
    if where:
        sql += " AND " + where
    cursor.execute(sql, (cprid,) + tuple(params))
    cpr = cursor.fetchone()
    if not cpr:
        cursor.close(); conn.close()
        return jsonify({'error': 'Không tìm thấy yêu cầu mua', 'code': 404}), 404
    cpr['Items'] = load_cpr_items(cursor, cprid)
    cursor.execute("""
        SELECT o.code AS OrderID, o.status AS Status
        FROM sales_order o JOIN customer_purchase_request r ON r.id = o.source_cpr_id
        WHERE r.code=%s ORDER BY o.id
    """, (cprid,))
    cpr['ConvertedOrders'] = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(cpr))


@app.route('/api/customer-purchase-requests/<cprid>/status', methods=['PATCH'])
@limiter.limit("20 per minute")
def update_customer_purchase_request_status(cprid):
    claims = get_jwt()
    role = claims.get('role')
    if role not in ('admin', 'org_manager', 'org_staff', 'customer'):
        return jsonify({'error': 'Forbidden: Không có quyền cập nhật yêu cầu mua', 'code': 403}), 403
    d = request.get_json(silent=True) or {}
    extra_fields = set(d.keys()) - {'Status', 'RejectReason'}
    if extra_fields:
        return jsonify({'error': f'Phát hiện trường không được phép (Mass Assignment): {", ".join(sorted(extra_fields))}', 'code': 400}), 400
    new_status = d.get('Status')
    if new_status not in ('Submitted', 'Approved', 'Rejected', 'Cancelled'):
        return jsonify({'error': 'Trạng thái không hợp lệ (Submitted/Approved/Rejected/Cancelled)', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT r.id, r.status AS Status, r.requested_by_user_id AS RequestedByUserID, cu.code AS CustomerCode
            FROM customer_purchase_request r JOIN customer cu ON cu.id = r.customer_id
            WHERE r.code=%s FOR UPDATE
        """, (cprid,))
        cpr = cursor.fetchone()
        if not cpr:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy yêu cầu mua', 'code': 404}), 404

        if role == 'admin':
            # Admin duyệt/từ chối yêu cầu đã được tổ chức gửi lên; việc "gửi" (Draft→Submitted)
            # là duyệt nội bộ của tổ chức, admin không làm thay.
            if new_status == 'Submitted':
                conn.rollback()
                return jsonify({'error': 'Forbidden: Duyệt nội bộ do quản lý tổ chức thực hiện', 'code': 403}), 403
        else:
            owns = claims_customer_code(claims) == cpr['CustomerCode']
            if not owns:
                conn.rollback()
                return jsonify({'error': 'Forbidden: Không có quyền trên yêu cầu mua này', 'code': 403}), 403
            if role == 'org_manager':
                if new_status not in ('Submitted', 'Cancelled'):
                    conn.rollback()
                    return jsonify({'error': 'Forbidden: Quản lý tổ chức chỉ duyệt nội bộ hoặc hủy yêu cầu', 'code': 403}), 403
            elif role == 'org_staff':
                # Nhân viên chỉ hủy Draft do CHÍNH MÌNH tạo
                my_user_id = user_id_by_username(cursor, claims.get('sub'))
                if (new_status != 'Cancelled' or cpr['Status'] != 'Draft'
                        or not my_user_id or cpr.get('RequestedByUserID') != my_user_id):
                    conn.rollback()
                    return jsonify({'error': 'Forbidden: Nhân viên chỉ được hủy yêu cầu Nháp do chính mình tạo', 'code': 403}), 403
            elif new_status != 'Cancelled':
                conn.rollback()
                return jsonify({'error': 'Forbidden: Khách hàng chỉ được hủy yêu cầu', 'code': 403}), 403

        if cpr['Status'] == new_status:
            conn.commit()
            return jsonify({'message': f'Yêu cầu mua đã ở trạng thái {new_status}'})
        if cpr['Status'] in ('Converted', 'Rejected', 'Cancelled'):
            conn.rollback()
            return jsonify({'error': f'Yêu cầu mua đã ở trạng thái cuối ({cpr["Status"]})', 'code': 409}), 409
        # K17: yêu cầu đã duyệt nhưng chưa chuyển đơn vẫn hủy/từ chối được (không kẹt mãi)
        if new_status == 'Cancelled' and cpr['Status'] not in ('Draft', 'Submitted', 'Approved'):
            conn.rollback()
            return jsonify({'error': 'Chỉ có thể hủy yêu cầu chưa chuyển thành đơn', 'code': 409}), 409
        if new_status == 'Submitted' and cpr['Status'] != 'Draft':
            conn.rollback()
            return jsonify({'error': 'Chỉ có thể duyệt nội bộ yêu cầu đang ở trạng thái Nháp', 'code': 409}), 409
        if (new_status == 'Approved' and cpr['Status'] != 'Submitted') or \
                (new_status == 'Rejected' and cpr['Status'] not in ('Submitted', 'Approved')):
            conn.rollback()
            return jsonify({'error': 'Chỉ có thể duyệt yêu cầu đã gửi', 'code': 409}), 409
        if new_status in ('Submitted', 'Approved'):
            blocked = self_approval_response(cpr.get('RequestedByUserID'),
                                             user_id_by_username(cursor, claims.get('sub')))
            if blocked:
                conn.rollback()
                return blocked
        if new_status == 'Approved':
            cursor.execute("SELECT 1 FROM customer WHERE code=%s AND (deleted_at IS NOT NULL OR status<>'Active')",
                           (cpr['CustomerCode'],))
            if cursor.fetchone():
                conn.rollback()
                return jsonify({'error': 'Khách hàng đã ngừng hoạt động', 'code': 409}), 409

        reject_reason = str(d.get('RejectReason') or '').strip()[:255] or None
        if new_status == 'Rejected' and not reject_reason:
            conn.rollback()
            return jsonify({'error': 'Cần nhập RejectReason khi từ chối', 'code': 400}), 400
        if new_status == 'Submitted':
            cursor.execute("UPDATE customer_purchase_request SET status='Submitted' WHERE id=%s", (cpr['id'],))
        elif new_status == 'Approved':
            cursor.execute("""
                UPDATE customer_purchase_request
                SET status='Approved', approved_by_user_id=%s, approved_at=NOW(), reject_reason=NULL
                WHERE id=%s
            """, (user_id_by_username(cursor, current_identity()), cpr['id']))
        elif new_status == 'Rejected':
            cursor.execute("""
                UPDATE customer_purchase_request SET status='Rejected', reject_reason=%s WHERE id=%s
            """, (reject_reason, cpr['id']))
        else:
            cursor.execute("UPDATE customer_purchase_request SET status='Cancelled' WHERE id=%s", (cpr['id'],))
        audit(cursor, 'CPR_STATUS_CHANGED', entity_type='cpr', entity_id=cprid,
              from_status=cpr['Status'], to_status=new_status,
              detail=reject_reason if new_status == 'Rejected' else None)
        conn.commit()
        return jsonify({'message': f'Đã cập nhật yêu cầu mua sang {new_status}', 'CPRID': cprid})
    except Exception:
        if conn: conn.rollback()
        raise
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


@app.route('/api/customer-purchase-requests/<cprid>/convert', methods=['POST'])
@limiter.limit("10 per minute")
def convert_customer_purchase_request(cprid):
    err = admin_required()
    if err: return err

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, status AS Status, customer_id, requested_date FROM customer_purchase_request
            WHERE code=%s FOR UPDATE
        """, (cprid,))
        cpr = cursor.fetchone()
        if not cpr:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy yêu cầu mua', 'code': 404}), 404
        if cpr['Status'] == 'Converted':
            conn.rollback()
            return jsonify({'error': 'Yêu cầu mua đã được chuyển thành đơn bán trước đó', 'code': 409}), 409
        if cpr['Status'] != 'Approved':
            conn.rollback()
            return jsonify({'error': f'Chỉ chuyển yêu cầu đã duyệt (hiện tại: {cpr["Status"]})', 'code': 409}), 409

        cursor.execute("SELECT 1 FROM customer WHERE id=%s AND (deleted_at IS NOT NULL OR status<>'Active')",
                       (cpr['customer_id'],))
        if cursor.fetchone():
            conn.rollback()
            return jsonify({'error': 'Khách hàng đã ngừng hoạt động', 'code': 409}), 409

        cursor.execute("""
            SELECT i.line_no, i.product_id, i.quantity, i.est_unit_price, t.rate AS vat_rate
            FROM customer_purchase_request_item i
            JOIN product p ON p.id = i.product_id JOIN tax_rate t ON t.id = p.tax_rate_id
            WHERE i.cpr_id=%s ORDER BY i.line_no
        """, (cpr['id'],))
        items = cursor.fetchall()
        if not items:
            conn.rollback()
            return jsonify({'error': 'Yêu cầu mua không có dòng hàng', 'code': 409}), 409

        # v2: một CPR chuyển thành MỘT đơn bán nhiều dòng (v1 tách mỗi dòng thành một đơn)
        created_by = user_id_by_username(cursor, get_jwt().get('sub'))
        order_code = next_code(cursor, 'SO', 'ORD')
        cursor.execute("""
            INSERT INTO sales_order (code, customer_id, source_cpr_id, order_date, status,
                                     payment_method_code, created_by_user_id, requested_date)
            VALUES (%s, %s, %s, CURDATE(), 'Pending', 'BANK_TRANSFER', %s, %s)
        """, (order_code, cpr['customer_id'], cpr['id'], created_by, cpr.get('requested_date')))
        order_pk = cursor.lastrowid
        for item in items:
            cursor.execute("""
                INSERT INTO sales_order_item (order_id, line_no, product_id, quantity, unit_price, vat_rate)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (order_pk, item['line_no'], item['product_id'], int(item['quantity']),
                  item['est_unit_price'] or 0, item['vat_rate']))
        cursor.execute("""
            UPDATE customer_purchase_request SET status='Converted', converted_at=NOW() WHERE id=%s
        """, (cpr['id'],))
        audit(cursor, 'CPR_CONVERTED', entity_type='cpr', entity_id=cprid,
              from_status='Approved', to_status='Converted', detail='Orders=' + order_code)
        conn.commit()
        return jsonify({
            'message': 'Đã chuyển yêu cầu mua thành đơn bán',
            'CPRID': cprid,
            'OrderIDs': [order_code],
        }), 201
    except IntegrityError:
        if conn: conn.rollback()
        return jsonify({'error': 'Không thể chuyển yêu cầu mua thành đơn bán (vi phạm ràng buộc dữ liệu)', 'code': 409}), 409
    except Exception:
        if conn: conn.rollback()
        raise
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


# ══════════════════════════════════════════════════════
#  SUPPLIER
# ══════════════════════════════════════════════════════

class ApiError(Exception):
    """Lỗi nghiệp vụ có mã HTTP; endpoint bắt lại, rollback rồi trả JSON."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def api_error_response(err):
    return jsonify({'error': err.message, 'code': err.status}), err.status


def get_or_create_lookup(cursor, table, column, value, extra_cols=None):
    """Trả về id của dòng danh mục có `column`=value, tạo mới nếu chưa có."""
    cursor.execute(f"SELECT id FROM {table} WHERE {column}=%s", (value,))
    row = cursor.fetchone()
    if row:
        return row['id']
    cols = {column: value, **(extra_cols or {})}
    cursor.execute(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
        tuple(cols.values()),
    )
    return cursor.lastrowid


SUPPLIER_SELECT = """
    SELECT s.code AS SupplierID, s.name AS SupplierName, s.phone AS ContactNumber,
           s.address AS Location, s.tax_code AS TaxCode, s.email AS Email, s.rating AS Rating,
           s.id AS SupplierPK
    FROM supplier s
    WHERE s.deleted_at IS NULL
"""


@app.route('/api/suppliers', methods=['GET'])
@limiter.limit("30 per minute")
def get_suppliers():
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(SUPPLIER_SELECT + " ORDER BY s.code")
    data = cursor.fetchall()
    rates = supplier_stats.on_time(cursor, date.today())
    for row in data:      # K28: chưa có PO đến hạn => None (không suy ra 100%)
        row['OnTimeRate'], row['OnTimeSample'] = rates.get(row.pop('SupplierPK', None), (None, 0))
    cursor.close(); conn.close()
    return jsonify(json_safe(data))

@app.route('/api/suppliers', methods=['POST'])
@limiter.limit("10 per minute")
def add_supplier():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    try:
        rating = parse_int(d.get('Rating', 5))
    except (TypeError, ValueError):
        return jsonify({'error': 'Rating không hợp lệ', 'code': 400}), 400
    if rating < 1 or rating > 5:
        return jsonify({'error': 'Rating phải trong khoảng 1-5', 'code': 400}), 400
    # OnTimeRate không còn là cột nhập tay: được tính từ PO/GRN (v_supplier_performance)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO supplier (code, name, phone, address, tax_code, email, rating)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (d['SupplierID'], d['SupplierName'], d['ContactNumber'], d['Location'],
              d.get('TaxCode') or None, d.get('Email') or None, rating))
        audit(cursor, 'SUPPLIER_CREATED', entity_type='supplier', entity_id=str(d['SupplierID'])[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Supplier added'}), 201

@app.route('/api/suppliers/<sid>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_supplier(sid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, SUPPLIER_ALLOWED_UPDATE)
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if 'SupplierID' in clean and clean['SupplierID'] != sid:
        return jsonify({'error': 'Không được phép thay đổi mã SupplierID', 'code': 400}), 400
    for req_field in ('SupplierName', 'ContactNumber', 'Location'):
        if not clean.get(req_field):
            return jsonify({'error': f'Thiếu trường bắt buộc: {req_field}', 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT rating FROM supplier WHERE code=%s AND deleted_at IS NULL FOR UPDATE", (sid,))
        existing = cursor.fetchone()
        if not existing:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy nhà cung cấp', 'code': 404}), 404
        try:
            rating = parse_int(clean.get('Rating', existing['rating']))
        except (TypeError, ValueError):
            conn.rollback()
            return jsonify({'error': 'Rating không hợp lệ', 'code': 400}), 400
        if rating < 1 or rating > 5:
            conn.rollback()
            return jsonify({'error': 'Rating phải trong khoảng 1-5', 'code': 400}), 400
        cursor.execute("""
            UPDATE supplier SET name=%s, phone=%s, address=%s, tax_code=%s, email=%s, rating=%s
            WHERE code=%s
        """, (clean['SupplierName'], clean['ContactNumber'], clean['Location'],
              clean.get('TaxCode') or None, clean.get('Email') or None, rating, sid))
        audit(cursor, 'SUPPLIER_UPDATED', entity_type='supplier', entity_id=str(sid)[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Supplier updated'})

@app.route('/api/suppliers/<sid>', methods=['DELETE'])
@limiter.limit("10 per minute")
def delete_supplier(sid):
    """Xóa mềm (deleted_at): đơn mua cũ vẫn tham chiếu được nhà cung cấp."""
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE supplier SET deleted_at=NOW(), status='Inactive' WHERE code=%s AND deleted_at IS NULL
        """, (sid,))
        if cursor.rowcount == 0:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy nhà cung cấp', 'code': 404}), 404
        audit(cursor, 'SUPPLIER_DELETED', entity_type='supplier', entity_id=str(sid)[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Supplier deleted'})


# ══════════════════════════════════════════════════════
#  PRODUCT
# ══════════════════════════════════════════════════════

PRODUCT_SELECT = """
    SELECT p.sku AS ProductID, p.name AS ProductName, pc.name AS Category, p.list_price AS UnitPrice,
           (SELECT s.code FROM supplier_product sp JOIN supplier s ON s.id = sp.supplier_id
             WHERE sp.product_id = p.id AND sp.is_preferred = 1 LIMIT 1) AS SupplierID,
           (SELECT sp.unit_cost FROM supplier_product sp
             WHERE sp.product_id = p.id AND sp.is_preferred = 1 LIMIT 1) AS UnitCost,
           u.code AS Unit, p.origin_country AS Origin,
           p.tracking_mode AS TrackingMode, p.has_expiry AS HasExpiry
    FROM product p
    LEFT JOIN product_category pc ON pc.id = p.category_id
    JOIN unit_of_measure u ON u.id = p.uom_id
    WHERE p.deleted_at IS NULL
"""


def parse_unit_cost(value):
    """Giá mua của nhà cung cấp; None/'' = không đổi."""
    if value in (None, ''):
        return None
    try:
        cost = to_money(value, 'UnitCost')
    except ValueError as e:
        raise ApiError(str(e), 400)
    if cost < 0:
        raise ApiError('UnitCost không được âm', 400)
    return cost


def set_preferred_supplier(cursor, product_pk, supplier_code, unit_cost=None):
    """Đặt nhà cung cấp ưu tiên duy nhất của sản phẩm (tạo liên kết nếu chưa có)."""
    supplier_pk = id_of(cursor, 'supplier', supplier_code)
    if not supplier_pk:
        raise ApiError('Nhà cung cấp không tồn tại', 400)
    cursor.execute("UPDATE supplier_product SET is_preferred=0 WHERE product_id=%s", (product_pk,))
    cursor.execute("""
        INSERT INTO supplier_product (supplier_id, product_id, is_preferred) VALUES (%s, %s, 1)
        ON DUPLICATE KEY UPDATE is_preferred=1
    """, (supplier_pk, product_pk))
    if unit_cost is not None:
        cursor.execute("UPDATE supplier_product SET unit_cost=%s WHERE supplier_id=%s AND product_id=%s",
                       (unit_cost, supplier_pk, product_pk))


@app.route('/api/products', methods=['GET'])
@limiter.limit("30 per minute")
def get_products():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(PRODUCT_SELECT + " ORDER BY p.sku")
    data = cursor.fetchall()
    cursor.close(); conn.close()
    for row in data:
        row['HasExpiry'] = bool(row.get('HasExpiry'))
    if get_jwt().get('role') != 'admin':       # K13: khách không thấy nhà cung cấp, giá vốn
        for row in data:
            row.pop('SupplierID', None)
            row.pop('UnitCost', None)
    return jsonify(json_safe(data))

@app.route('/api/products', methods=['POST'])
@limiter.limit("10 per minute")
def add_product():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    try:
        unit_price = to_money(d.get('UnitPrice', 0), 'UnitPrice')
    except (TypeError, ValueError):
        return jsonify({'error': 'UnitPrice không hợp lệ', 'code': 400}), 400
    if unit_price < 0:
        return jsonify({'error': 'UnitPrice không được âm', 'code': 400}), 400
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        category_id = get_or_create_lookup(cursor, 'product_category', 'name', str(d['Category']).strip())
        unit = str(d.get('Unit') or 'Cái').strip()
        uom_id = get_or_create_lookup(cursor, 'unit_of_measure', 'code', unit, {'name': unit})
        tax_id = id_of_tax(cursor, 'VAT10')
        cursor.execute("""
            INSERT INTO product (sku, name, category_id, uom_id, tax_rate_id, origin_country, list_price)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (d['ProductID'], d['ProductName'], category_id, uom_id, tax_id,
              d.get('Origin', 'Việt Nam'), unit_price))
        set_preferred_supplier(cursor, cursor.lastrowid, d['SupplierID'], parse_unit_cost(d.get('UnitCost')))
        audit(cursor, 'PRODUCT_CREATED', entity_type='product', entity_id=str(d['ProductID'])[:40])
        conn.commit()
    except ApiError as e:
        conn.rollback()
        return api_error_response(e)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Product added'}), 201


def id_of_tax(cursor, code):
    cursor.execute("SELECT id FROM tax_rate WHERE code=%s", (code,))
    return cursor.fetchone()['id']


@app.route('/api/products/<pid>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_product(pid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, PRODUCT_ALLOWED_UPDATE)
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if 'ProductID' in clean and clean['ProductID'] != pid:
        return jsonify({'error': 'Không được phép thay đổi mã ProductID', 'code': 400}), 400
    for req_field in ('ProductName', 'Category', 'UnitPrice', 'SupplierID'):
        if clean.get(req_field) is None or str(clean.get(req_field)).strip() == '':
            return jsonify({'error': f'Thiếu trường bắt buộc: {req_field}', 'code': 400}), 400
    try:
        unit_price = to_money(clean.get('UnitPrice', 0), 'UnitPrice')
    except (TypeError, ValueError):
        return jsonify({'error': 'UnitPrice không hợp lệ', 'code': 400}), 400
    if unit_price < 0:
        return jsonify({'error': 'UnitPrice không được âm', 'code': 400}), 400
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        product_pk = id_of(cursor, 'product', pid, lock=True)
        if not product_pk:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy sản phẩm', 'code': 404}), 404
        category_id = get_or_create_lookup(cursor, 'product_category', 'name', str(clean['Category']).strip())
        unit = str(clean.get('Unit') or 'Cái').strip()
        uom_id = get_or_create_lookup(cursor, 'unit_of_measure', 'code', unit, {'name': unit})
        cursor.execute("""
            UPDATE product SET name=%s, category_id=%s, uom_id=%s, origin_country=%s, list_price=%s WHERE id=%s
        """, (clean['ProductName'], category_id, uom_id, clean.get('Origin', 'Việt Nam'), unit_price, product_pk))
        set_preferred_supplier(cursor, product_pk, clean['SupplierID'], parse_unit_cost(clean.get('UnitCost')))
        audit(cursor, 'PRODUCT_UPDATED', entity_type='product', entity_id=str(pid)[:40])
        conn.commit()
    except ApiError as e:
        conn.rollback()
        return api_error_response(e)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Product updated'})

@app.route('/api/products/<pid>', methods=['DELETE'])
@limiter.limit("10 per minute")
def delete_product(pid):
    """Xóa mềm: chứng từ cũ (đơn bán, phiếu nhập...) vẫn tham chiếu được sản phẩm."""
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE product SET deleted_at=NOW(), status='Discontinued' WHERE sku=%s AND deleted_at IS NULL
        """, (pid,))
        if cursor.rowcount == 0:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy sản phẩm', 'code': 404}), 404
        audit(cursor, 'PRODUCT_DELETED', entity_type='product', entity_id=str(pid)[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Product deleted'})


# ══════════════════════════════════════════════════════
#  WAREHOUSE
# ══════════════════════════════════════════════════════

WAREHOUSE_SELECT = """
    SELECT w.code AS WarehouseID, w.name AS WarehouseName, w.address AS Location,
           w.capacity_units AS Capacity, w.province_code AS ProvinceCode
    FROM warehouse w WHERE w.deleted_at IS NULL
"""


@app.route('/api/warehouses', methods=['GET'])
@limiter.limit("30 per minute")
def get_warehouses():
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(WAREHOUSE_SELECT + " ORDER BY w.code")
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))

@app.route('/api/warehouses', methods=['POST'])
@limiter.limit("10 per minute")
def add_warehouse():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    try:
        capacity = parse_int(d['Capacity'])
    except (TypeError, ValueError):
        return jsonify({'error': 'Capacity không hợp lệ', 'code': 400}), 400
    if capacity < 1:
        return jsonify({'error': 'Capacity phải lớn hơn 0', 'code': 400}), 400
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO warehouse (code, name, address, capacity_units, province_code)
            VALUES (%s, %s, %s, %s, %s)
        """, (d['WarehouseID'], d['WarehouseName'], d['Location'], capacity, d.get('ProvinceCode')))
        audit(cursor, 'WAREHOUSE_CREATED', entity_type='warehouse', entity_id=str(d['WarehouseID'])[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Warehouse added'}), 201

@app.route('/api/warehouses/<wid>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_warehouse(wid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, WAREHOUSE_ALLOWED_UPDATE)
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if 'WarehouseID' in clean and clean['WarehouseID'] != wid:
        return jsonify({'error': 'Không được phép thay đổi mã WarehouseID', 'code': 400}), 400
    for req_field in ('WarehouseName', 'Location', 'Capacity'):
        if clean.get(req_field) is None or str(clean.get(req_field)).strip() == '':
            return jsonify({'error': f'Thiếu trường bắt buộc: {req_field}', 'code': 400}), 400
    try:
        capacity = parse_int(clean.get('Capacity', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Capacity không hợp lệ', 'code': 400}), 400
    if capacity < 1:
        return jsonify({'error': 'Capacity phải lớn hơn 0', 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE warehouse SET name=%s, address=%s, capacity_units=%s, province_code=%s
            WHERE code=%s AND deleted_at IS NULL
        """, (clean['WarehouseName'], clean['Location'], capacity, clean.get('ProvinceCode'), wid))
        cursor.execute("SELECT 1 FROM warehouse WHERE code=%s AND deleted_at IS NULL", (wid,))
        if not cursor.fetchone():
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy kho hàng', 'code': 404}), 404
        audit(cursor, 'WAREHOUSE_UPDATED', entity_type='warehouse', entity_id=str(wid)[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Warehouse updated'})

@app.route('/api/warehouses/<wid>', methods=['DELETE'])
@limiter.limit("10 per minute")
def delete_warehouse(wid):
    """Xóa mềm; không cho xóa kho còn hàng."""
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT w.id, COALESCE((SELECT SUM(b.on_hand) FROM stock_balance b WHERE b.warehouse_id=w.id), 0) AS stock
            FROM warehouse w WHERE w.code=%s AND w.deleted_at IS NULL FOR UPDATE
        """, (wid,))
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy kho hàng', 'code': 404}), 404
        if int(row['stock']) > 0:
            conn.rollback()
            return jsonify({'error': 'Kho còn hàng tồn, không thể xóa', 'code': 409}), 409
        cursor.execute("UPDATE warehouse SET deleted_at=NOW(), status='Inactive' WHERE id=%s", (row['id'],))
        audit(cursor, 'WAREHOUSE_DELETED', entity_type='warehouse', entity_id=str(wid)[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Warehouse deleted'})


# ══════════════════════════════════════════════════════
#  INVENTORY  (stock_balance + sổ kho stock_movement)
# ══════════════════════════════════════════════════════

INVENTORY_SELECT = """
    SELECT CAST(b.id AS CHAR) AS InventoryID, b.on_hand AS QuantityAvailable, b.reserved AS QuantityReserved,
           b.on_hand - b.reserved AS AvailableToSell,
           p.sku AS ProductID, w.code AS WarehouseID
    FROM stock_balance b
    JOIN product p ON p.id = b.product_id
    JOIN warehouse w ON w.id = b.warehouse_id
"""

# Mã chứng từ gốc của một dòng sổ kho (reference_type + reference_id -> mã)
MOVEMENT_FROM = """
    FROM stock_movement m
    JOIN product p ON p.id = m.product_id
    JOIN warehouse w ON w.id = m.warehouse_id
    LEFT JOIN app_user mu ON mu.id = m.created_by_user_id
    LEFT JOIN goods_receipt rg ON m.reference_type='GoodsReceipt' AND rg.id = m.reference_id
    LEFT JOIN sales_shipment rs ON m.reference_type='SalesShipment' AND rs.id = m.reference_id
    LEFT JOIN sales_order ro ON m.reference_type='SalesOrder' AND ro.id = m.reference_id
    LEFT JOIN sales_return rr ON m.reference_type='SalesReturn' AND rr.id = m.reference_id
    LEFT JOIN stocktake_session rk ON m.reference_type='Stocktake' AND rk.id = m.reference_id
    LEFT JOIN production_order rp ON m.reference_type='ProductionOrder' AND rp.id = m.reference_id
"""
MOVEMENT_REF_CODE = "COALESCE(rg.code, rs.code, ro.code, rr.code, rk.code, rp.code)"
MOVEMENT_COLS = f"""
    m.id AS TransactionID, m.movement_type AS TransactionType, p.sku AS ProductID,
    w.code AS WarehouseID, m.quantity_delta AS QuantityChange, m.quantity_after AS QuantityAfter,
    m.reference_type AS ReferenceType, {MOVEMENT_REF_CODE} AS ReferenceID, m.note AS Note,
    mu.username AS PerformedBy, m.created_at AS CreatedAt
"""


def lock_balance_product(cursor, balance_id):
    """Khóa sản phẩm của một dòng số dư TRƯỚC khi khóa chính dòng đó (cùng thứ tự với các luồng khác)."""
    cursor.execute("SELECT product_id FROM stock_balance WHERE id=%s", (balance_id,))
    row = cursor.fetchone()
    if row and 'product_id' in row:
        supply.lock_products(cursor, [row['product_id']])


@app.route('/api/inventory', methods=['GET'])
@limiter.limit("30 per minute")
def get_inventory():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    if get_jwt().get('role') == 'admin':
        cursor.execute(INVENTORY_SELECT + " ORDER BY b.id")
    else:       # K13: khách chỉ thấy tổng khả dụng theo sản phẩm, không thấy từng kho
        cursor.execute("""
            SELECT p.sku AS ProductID,
                   CAST(SUM(GREATEST(b.on_hand - b.reserved - COALESCE(x.quantity, 0), 0)) AS SIGNED) AS QuantityAvailable
            FROM stock_balance b JOIN product p ON p.id = b.product_id
            LEFT JOIN (SELECT d.warehouse_id, d.product_id, SUM(d.quantity) AS quantity
                       FROM stock_detail d JOIN lot t ON t.id = d.lot_id WHERE t.expiry_date < %s
                       GROUP BY d.warehouse_id, d.product_id) x
                   ON x.warehouse_id = b.warehouse_id AND x.product_id = b.product_id
            WHERE p.deleted_at IS NULL GROUP BY p.sku ORDER BY p.sku
        """, (date.today(),))
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))

@app.route('/api/inventory', methods=['POST'])
@limiter.limit("10 per minute")
def add_inventory():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    try:
        qty = parse_int(d.get('QuantityAvailable') if d.get('QuantityAvailable') is not None else 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Số lượng tồn kho không hợp lệ', 'code': 400}), 400
    if qty < 0:
        return jsonify({'error': 'Số lượng tồn kho không được âm (>= 0)', 'code': 400}), 400
    conn = get_connection()
    conn.start_transaction(isolation_level=supply.ISOLATION)
    cursor = conn.cursor(dictionary=True)
    try:
        product_pk = id_of(cursor, 'product', d['ProductID'])
        warehouse_pk = id_of(cursor, 'warehouse', d['WarehouseID'])
        if not product_pk or not warehouse_pk:
            conn.rollback()
            return jsonify({'error': 'Sản phẩm hoặc kho không tồn tại', 'code': 400}), 400
        cursor.execute("SELECT 1 FROM stock_balance WHERE warehouse_id=%s AND product_id=%s",
                       (warehouse_pk, product_pk))
        if cursor.fetchone():
            conn.rollback()
            return jsonify({'error': 'Sản phẩm đã có bản ghi tồn trong kho này', 'code': 409}), 409
        if qty > 0:
            supply.lock_products(cursor, [product_pk])
            result = stock_change(cursor, product_pk, warehouse_pk, qty, 'OpeningBalance',
                                  note='Tồn đầu kỳ', user_id=user_id_by_username(cursor, current_identity()))
            supply.recompute(cursor, [product_pk], 'Nhập tồn đầu kỳ', user_id_by_username(cursor, current_identity()))
            inventory_id = result['BalanceID']
        else:
            cursor.execute("INSERT INTO stock_balance (warehouse_id, product_id, on_hand) VALUES (%s, %s, 0)",
                           (warehouse_pk, product_pk))
            inventory_id = cursor.lastrowid
        audit(cursor, 'INVENTORY_CREATED', entity_type='inventory', entity_id=str(inventory_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Inventory added', 'InventoryID': str(inventory_id)}), 201

@app.route('/api/inventory/<iid>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_inventory(iid):
    """Đổi số lượng = ghi một dòng ManualAdjustment vào sổ kho (không sửa thẳng số dư)."""
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, INVENTORY_ALLOWED_UPDATE)
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if 'InventoryID' in clean and str(clean['InventoryID']) != str(iid):
        return jsonify({'error': 'Không được phép thay đổi mã InventoryID', 'code': 400}), 400
    for req_field in ('ProductID', 'WarehouseID'):
        if not clean.get(req_field):
            return jsonify({'error': f'Thiếu trường bắt buộc: {req_field}', 'code': 400}), 400
    try:
        qty = parse_int(clean.get('QuantityAvailable') if clean.get('QuantityAvailable') is not None else 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Số lượng tồn kho không hợp lệ', 'code': 400}), 400
    if qty < 0:
        return jsonify({'error': 'Số lượng tồn kho không được âm (>= 0)', 'code': 400}), 400
    conn = get_connection()
    conn.start_transaction(isolation_level=supply.ISOLATION)
    cursor = conn.cursor(dictionary=True)
    try:
        lock_balance_product(cursor, iid)
        cursor.execute("""
            SELECT b.id, b.on_hand, b.product_id, b.warehouse_id, p.sku, w.code AS wcode
            FROM stock_balance b JOIN product p ON p.id=b.product_id JOIN warehouse w ON w.id=b.warehouse_id
            WHERE b.id=%s FOR UPDATE
        """, (iid,))
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy bản ghi tồn kho', 'code': 404}), 404
        if row['sku'] != clean['ProductID'] or row['wcode'] != clean['WarehouseID']:
            conn.rollback()
            return jsonify({'error': 'Không thể đổi sản phẩm/kho của bản ghi tồn; hãy tạo bản ghi mới', 'code': 400}), 400
        delta = qty - int(row['on_hand'])
        if delta:
            stock_change(cursor, row['product_id'], row['warehouse_id'], delta, 'ManualAdjustment',
                         note='Sửa tồn kho thủ công', user_id=user_id_by_username(cursor, current_identity()))
            supply.recompute(cursor, [row['product_id']], 'Điều chỉnh tồn kho',
                             user_id_by_username(cursor, current_identity()))
        audit(cursor, 'INVENTORY_UPDATED', entity_type='inventory', entity_id=str(iid)[:40])
        conn.commit()
    except ValueError as e:
        conn.rollback()
        return jsonify({'error': str(e), 'code': 409}), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Inventory updated'})

@app.route('/api/inventory/<iid>', methods=['DELETE'])
@limiter.limit("10 per minute")
def delete_inventory(iid):
    """Chỉ xóa được bản ghi tồn đã về 0 (số dư vẫn đối soát được với sổ kho)."""
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT on_hand FROM stock_balance WHERE id=%s FOR UPDATE", (iid,))
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy bản ghi tồn kho', 'code': 404}), 404
        if int(row['on_hand']) != 0:
            conn.rollback()
            return jsonify({'error': 'Chỉ xóa được bản ghi tồn kho đã về 0; hãy điều chỉnh về 0 trước', 'code': 409}), 409
        cursor.execute("DELETE FROM stock_balance WHERE id=%s", (iid,))
        audit(cursor, 'INVENTORY_DELETED', entity_type='inventory', entity_id=str(iid)[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Inventory deleted'})

@app.route('/api/inventory/adjust', methods=['POST'])
@limiter.limit("20 per minute")
def adjust_inventory():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'InventoryID', 'NewQuantity', 'Reason'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    inventory_id = str(clean.get('InventoryID') or '').strip()
    reason = str(clean.get('Reason') or '').strip()
    if not inventory_id or not reason:
        return jsonify({'error': 'Thiếu InventoryID hoặc Reason', 'code': 400}), 400
    if reason not in ADJUST_REASONS:
        return jsonify({'error': 'Lý do điều chỉnh không hợp lệ', 'code': 400}), 400
    try:
        new_quantity = parse_int(clean.get('NewQuantity'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Số lượng mới không hợp lệ', 'code': 400}), 400
    if new_quantity < 0:
        return jsonify({'error': 'Số lượng mới không được âm', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        lock_balance_product(cursor, inventory_id)
        cursor.execute(
            "SELECT id, on_hand, product_id, warehouse_id FROM stock_balance WHERE id=%s FOR UPDATE",
            (inventory_id,),
        )
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy bản ghi tồn kho', 'code': 404}), 404
        old_quantity = int(row['on_hand'])
        movement_id = None
        if new_quantity != old_quantity:
            result = stock_change(cursor, row['product_id'], row['warehouse_id'], new_quantity - old_quantity,
                                  'ManualAdjustment', note=reason,
                                  user_id=user_id_by_username(cursor, current_identity()))
            movement_id = result['MovementID']
            supply.recompute(cursor, [row['product_id']], f'Điều chỉnh tồn kho: {reason}',
                             user_id_by_username(cursor, current_identity()))
        audit(cursor, 'INVENTORY_ADJUSTED', entity_type='inventory', entity_id=str(inventory_id),
              detail=f'{old_quantity}->{new_quantity} Reason={reason}')
        conn.commit()
        return jsonify({
            'message': 'Điều chỉnh tồn kho thành công',
            'AdjustmentID': movement_id,
            'OldQuantity': old_quantity,
            'NewQuantity': new_quantity,
        })
    except ValueError as e:
        if conn: conn.rollback()
        return jsonify({'error': str(e), 'code': 409}), 409
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route('/api/inventory/transactions', methods=['GET'])
@limiter.limit("60 per minute")
def get_inventory_transactions():
    err = admin_required()
    if err: return err
    args = request.args
    filters = []
    params = []
    for field, column in (
        ('product_id', 'p.sku'),
        ('warehouse_id', 'w.code'),
        ('transaction_type', 'm.movement_type'),
        ('reference_id', MOVEMENT_REF_CODE),
    ):
        value = str(args.get(field) or '').strip()
        if value:
            filters.append(f"{column}=%s")
            params.append(value)
    try:
        limit = min(max(int(args.get('limit', 100)), 1), 500)
    except (TypeError, ValueError):
        return jsonify({'error': 'limit không hợp lệ', 'code': 400}), 400

    where_clause = (' WHERE ' + ' AND '.join(filters)) if filters else ''
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"""
        SELECT {MOVEMENT_COLS}, p.name AS ProductName, u.code AS Unit, w.name AS WarehouseName
        {MOVEMENT_FROM}
        JOIN unit_of_measure u ON u.id = p.uom_id
        {where_clause}
        ORDER BY m.created_at DESC, m.id DESC
        LIMIT {limit}
    """, tuple(params))
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))


# ══════════════════════════════════════════════════════
#  CUSTOMER
# ══════════════════════════════════════════════════════

@app.route('/api/customers', methods=['GET'])
@limiter.limit("30 per minute")
def get_customers():
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"""
        SELECT {CUSTOMER_COLS} FROM customer c WHERE c.deleted_at IS NULL ORDER BY c.code
    """)
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))

@app.route('/api/customers', methods=['POST'])
@limiter.limit("10 per minute")
def add_customer():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    customer_type = d.get('CustomerType', 'Individual')
    if customer_type not in ('Business', 'Individual'):
        return jsonify({'error': 'CustomerType không hợp lệ', 'code': 400}), 400
    # Khách hàng và tổ chức chung cột customer.code nên mã ORG tự sinh cũng phải được giữ chỗ
    if is_system_code(d.get('CustomerID') or '', 'ORG'):
        return reserved_code_response('CustomerID', 'ORG')
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO customer (code, name, phone, address, tax_code, customer_type)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (d['CustomerID'], d['CustomerName'], d['ContactNumber'], d['Address'],
              d.get('TaxCode') or None, customer_type))
        audit(cursor, 'CUSTOMER_CREATED', entity_type='customer', entity_id=str(d['CustomerID'])[:40])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Customer added'}), 201

@app.route('/api/customers/<cid>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_customer(cid):
    """Cập nhật TỪNG PHẦN: trường không gửi thì giữ nguyên (K15)."""
    claims = get_jwt()
    role = claims.get("role")
    d = request.get_json(silent=True) or {}

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(f"SELECT {CUSTOMER_COLS} FROM customer c WHERE c.code=%s AND c.deleted_at IS NULL", (cid,))
        current = cursor.fetchone()
        if not current:
            return jsonify({'error': 'Không tìm thấy khách hàng', 'code': 404}), 404

        if role == "admin":
            allowed = CUSTOMER_ALLOWED_UPDATE
        elif role in ('org_manager', 'customer') and claims_customer_code(claims) == cid:
            allowed = {'ContactNumber', 'Address'}          # K14: org_staff không sửa hồ sơ công ty
        else:
            return jsonify({'error': 'Forbidden: Không có quyền sửa hồ sơ khách hàng này', 'code': 403}), 403
        clean, err_msg = extract_whitelisted_fields(d, allowed)
        if err_msg:
            return jsonify({'error': err_msg, 'code': 400}), 400
        if 'CustomerID' in clean and clean.pop('CustomerID') != cid:
            return jsonify({'error': 'Không được phép thay đổi mã CustomerID', 'code': 400}), 400
        if not clean:
            return jsonify({'error': 'Không có trường hợp lệ để cập nhật', 'code': 400}), 400

        old_type = current.get('CustomerType') or 'Individual'
        customer_type = clean.get('CustomerType', old_type)
        if customer_type not in ('Business', 'Individual'):
            return jsonify({'error': 'CustomerType không hợp lệ', 'code': 400}), 400
        # Tổ chức có thể chưa có SĐT/địa chỉ: chỉ khách lẻ (và chính khách tự sửa) mới bắt buộc
        required = ['CustomerName']
        if customer_type != 'Business' or role != 'admin':
            required += ['ContactNumber', 'Address']
        for req_field in required:
            if req_field in clean and not str(clean[req_field] or '').strip():
                return jsonify({'error': f'Thiếu trường bắt buộc: {req_field}', 'code': 400}), 400
        if old_type == 'Business' and customer_type == 'Individual':
            cursor.execute("SELECT 1 FROM app_user u JOIN customer c ON c.id=u.customer_id WHERE c.code=%s "
                           "AND u.role_code IN ('org_manager','org_staff') AND u.deleted_at IS NULL LIMIT 1", (cid,))
            if cursor.fetchone():
                return jsonify({'error': 'Tổ chức đang có tài khoản thành viên, không thể đổi thành khách lẻ',
                                'code': 409}), 409

        columns = {'CustomerName': 'name', 'ContactNumber': 'phone', 'Address': 'address',
                   'TaxCode': 'tax_code', 'CustomerType': 'customer_type'}
        sets = [f"{columns[k]}=%s" for k in columns if k in clean]
        params = [clean[k] or None for k in columns if k in clean]
        cursor.execute(f"UPDATE customer SET {', '.join(sets)} WHERE code=%s", (*params, cid))
        audit(cursor, 'CUSTOMER_UPDATED', entity_type='customer', entity_id=str(cid)[:40],
              detail='Fields: ' + ', '.join(sorted(clean)))
        conn.commit()
        return jsonify({'message': 'Customer updated'})
    except Exception as e:
        conn.rollback()
        app.logger.error("CUSTOMER UPDATE FAILED | CustomerID=%s | %s", cid, type(e).__name__)
        raise
    finally:
        cursor.close()
        conn.close()

@app.route('/api/customers/<cid>', methods=['DELETE'])
@limiter.limit("10 per minute")
def delete_customer(cid):
    """Xóa mềm: đơn hàng/hóa đơn cũ vẫn tham chiếu được khách hàng."""
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE customer SET deleted_at=NOW(), status='Inactive' WHERE code=%s AND deleted_at IS NULL
        """, (cid,))
        if cursor.rowcount == 0:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy khách hàng', 'code': 404}), 404
        audit(cursor, 'CUSTOMER_DELETED', entity_type='customer', entity_id=str(cid)[:40])
        conn.commit()
        invalidate_account_cache()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Customer deleted'})


# ══════════════════════════════════════════════════════
#  ORDERS  (sales_order + sales_order_item; xuất kho = sales_shipment; hóa đơn khi duyệt)
# ══════════════════════════════════════════════════════

ORDER_SELECT = """
    SELECT o.code AS OrderID, o.order_date AS OrderDate, t.subtotal AS Bill, cu.code AS CustomerID,
           (SELECT p.sku FROM sales_order_item i JOIN product p ON p.id = i.product_id
             WHERE i.order_id = o.id ORDER BY i.line_no LIMIT 1) AS ProductID,
           (SELECT COALESCE(SUM(i.quantity), 0) FROM sales_order_item i WHERE i.order_id = o.id) AS Quantity,
           o.status AS Status, inv.invoice_no AS InvoiceNumber, o.requested_date AS RequestedDate,
           (SELECT i.vat_rate FROM sales_order_item i WHERE i.order_id = o.id ORDER BY i.line_no LIMIT 1) AS VatRate,
           t.vat_total AS VatAmount, pm.name AS PaymentMethod,
           IF(cu.customer_type = 'Business', cu.code, NULL) AS OrganizationID,
           cpr.code AS SourceCPRID, o.created_by_user_id AS CreatedByUserID,
           cu.name AS CustomerName, IF(cu.customer_type = 'Business', cu.name, NULL) AS OrganizationName,
           t.line_count AS ItemCount,
           (SELECT COALESCE(SUM(f.shipped_qty), 0) FROM v_so_item_fulfilment f WHERE f.order_id = o.id)
               AS ShippedQuantity,
           (SELECT c.reduced_subtotal + c.reduced_vat FROM sales_order_closure c WHERE c.order_id = o.id)
               AS ReducedTotal
    FROM sales_order o
    JOIN customer cu ON cu.id = o.customer_id
    JOIN v_sales_order_total t ON t.order_id = o.id
    JOIN payment_method pm ON pm.code = o.payment_method_code
    LEFT JOIN sales_invoice inv ON inv.order_id = o.id AND inv.status = 'Issued'
    LEFT JOIN customer_purchase_request cpr ON cpr.id = o.source_cpr_id
"""


def payment_code_from_name(name):
    code = PAYMENT_METHOD_TO_CODE.get(str(name or 'Tiền mặt').strip())
    if not code:
        raise ApiError('PaymentMethod không hợp lệ (Tiền mặt/Chuyển khoản/Ví điện tử)', 400)
    return code


@app.route('/api/orders', methods=['GET'])
@limiter.limit("30 per minute")
def get_orders():
    claims = get_jwt()
    role = claims.get("role")
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    order_by = " ORDER BY o.order_date DESC, o.id DESC"
    if role == "admin":
        cursor.execute(ORDER_SELECT + order_by)
    else:
        code = claims_customer_code(claims)
        if role in ORG_ROLES and not code:
            cursor.close(); conn.close()
            return jsonify({'error': 'Tài khoản chưa thuộc tổ chức nào', 'code': 403}), 403
        # Khách hàng / tổ chức chỉ thấy đơn của chính mình (VULN-02)
        cursor.execute(ORDER_SELECT + " WHERE cu.code=%s" + order_by, (code,))
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))

@app.route('/api/orders/<oid>', methods=['GET'])
@limiter.limit("120 per minute")
def get_order(oid):
    claims = get_jwt()
    role = claims.get("role")
    where, params = " WHERE o.code=%s", [oid]
    if role != "admin":
        code = claims_customer_code(claims)
        if role in ORG_ROLES and not code:
            return jsonify({'error': 'Tài khoản chưa thuộc tổ chức nào', 'code': 403}), 403
        # Đơn của khách/tổ chức khác trả 404 như không tồn tại
        where += " AND cu.code=%s"
        params.append(code)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(ORDER_SELECT + where, tuple(params))
        order = cursor.fetchone()
        if not order:
            return jsonify({'error': 'Không tìm thấy đơn hàng', 'code': 404}), 404
        cursor.execute("""
            SELECT i.id AS LineID, i.line_no AS LineNo, p.sku AS ProductID, p.name AS ProductName, u.code AS Unit,
                   i.quantity AS Quantity, i.unit_price AS UnitPrice, i.vat_rate AS VatRate,
                   i.line_net AS LineAmount, i.vat_amount AS VatAmount,
                   (SELECT COALESCE(SUM(ri.quantity), 0)
                      FROM sales_return_item ri JOIN sales_return r ON r.id = ri.return_id
                     WHERE ri.order_item_id = i.id
                       AND r.status IN ('Pending','Approved','Received')) AS ReturnedQuantity
            FROM sales_order_item i
            JOIN sales_order o ON o.id = i.order_id
            JOIN product p ON p.id = i.product_id
            JOIN unit_of_measure u ON u.id = p.uom_id
            WHERE o.code=%s
            ORDER BY i.line_no
        """, (oid,))
        items = cursor.fetchall()
        for item in items:
            item['ReturnedQuantity'] = int(item['ReturnedQuantity'])  # SUM trả Decimal
        cursor.execute("SELECT 1 FROM sales_order_closure c JOIN sales_order o ON o.id = c.order_id WHERE o.code=%s", (oid,))
        if cursor.fetchone():      # đơn đóng thiếu: chỉ trả được phần đã giao
            cursor.execute("SELECT i.line_no, f.shipped_qty FROM v_so_item_fulfilment f "
                           "JOIN sales_order_item i ON i.id = f.order_item_id "
                           "JOIN sales_order o ON o.id = i.order_id WHERE o.code=%s", (oid,))
            delivered = {r['line_no']: int(r['shipped_qty']) for r in cursor.fetchall()}
            for item in items:
                item['DeliveredQuantity'] = delivered[item['LineNo']]
        order['Items'] = items
        if role == 'admin':
            cursor.execute("""
                SELECT i.line_no AS LineNo, w.code AS WarehouseID, r.quantity AS Quantity, r.status AS Status,
                       r.created_at AS CreatedAt, r.closed_at AS ClosedAt
                FROM stock_reservation r
                JOIN sales_order_item i ON i.id = r.order_item_id
                JOIN sales_order o ON o.id = i.order_id
                JOIN warehouse w ON w.id = r.warehouse_id
                WHERE o.code=%s ORDER BY i.line_no, r.id
            """, (oid,))
            order['Reservations'] = cursor.fetchall()
        return jsonify(json_safe(order))
    finally:
        cursor.close()
        conn.close()

@app.route('/api/orders', methods=['POST'])
@limiter.limit("10 per minute")
def add_order():
    claims = get_jwt()
    role = claims.get("role")
    cid = claims.get("customer_id")
    raw_d = request.get_json(silent=True) or {}

    clean, err_msg = extract_whitelisted_fields(raw_d, ORDER_ALLOWED_CREATE)
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    for req_field in ('OrderDate', 'ProductID'):
        if not clean.get(req_field):
            return jsonify({'error': f'Thiếu trường bắt buộc: {req_field}', 'code': 400}), 400

    # Parameter Pollution & Privilege Escalation Mitigation:
    # Server-side authorization check (CWE-602): enforce identity from JWT claims
    vat_override = None
    if role == "admin":
        customer_code = clean.get('CustomerID')
        if not customer_code:
            return jsonify({'error': 'Thiếu mã khách hàng', 'code': 400}), 400
        if clean.get('VatRate') not in (None, ''):
            try:
                vat_override = parse_vat_rate(clean.get('VatRate'))
            except ValueError as ve:
                return jsonify({'error': str(ve), 'code': 400}), 400
    elif role in ORG_ROLES:
        # Thiết kế B2B (B2B_UPGRADE_PLAN §3.2): tổ chức chỉ ĐỀ XUẤT qua Customer Purchase
        # Request để manager/admin duyệt; không được tạo thẳng đơn bán (bỏ qua bước duyệt).
        return jsonify({
            'error': 'Forbidden: Tài khoản tổ chức gửi yêu cầu mua (customer-purchase-requests) để được duyệt, không tạo đơn trực tiếp',
            'code': 403,
        }), 403
    else:
        if not cid:
            return jsonify({'error': 'Forbidden: Yêu cầu đăng nhập tài khoản khách hàng', 'code': 403}), 403
        customer_code = cid

    # D7: mã đơn do server sinh
    if str(clean.get('OrderID') or '').strip():
        return jsonify({'error': 'Không được tự đặt mã đơn hàng; để trống để hệ thống sinh', 'code': 400,
                        'error_code': 'CLIENT_CODE_NOT_ALLOWED'}), 400
    try:
        qty = 1 if clean.get('Quantity') in (None, '') else parse_int(clean['Quantity'])
    except (TypeError, ValueError):
        return jsonify({'error': 'Số lượng không hợp lệ', 'code': 400}), 400
    if qty < 1:
        return jsonify({'error': 'Số lượng phải lớn hơn 0', 'code': 400}), 400
    try:
        payment_code = payment_code_from_name(clean.get('PaymentMethod'))
        order_date = parse_iso_date(clean.get('OrderDate'), 'OrderDate')
        requested_date = optional_date(clean.get('RequestedDate'), 'RequestedDate', order_date)
    except (ApiError, ValueError) as e:
        return jsonify({'error': getattr(e, 'message', str(e)), 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    order_code = None
    try:
        customer_pk, blocked = active_customer_id(cursor, customer_code)
        if blocked:
            return blocked

        cursor.execute("""
            SELECT p.id, p.list_price, t.rate FROM product p JOIN tax_rate t ON t.id = p.tax_rate_id
            WHERE p.sku=%s AND p.deleted_at IS NULL
        """, (clean['ProductID'],))
        prod = cursor.fetchone()
        if not prod:
            return jsonify({'error': 'Sản phẩm không tồn tại', 'code': 400}), 400

        # Tiền dùng Decimal (không float). Customer không được can thiệp giá —
        # server lấy từ giá danh mục. Admin được nhập Bill thủ công (thương lượng): quy ra đơn giá/dòng.
        unit_price = to_money(prod['list_price'], 'Đơn giá')
        if role == "admin" and clean.get('Bill') is not None:
            try:
                bill = to_money(clean['Bill'], 'Bill')
            except ValueError as ve:
                return jsonify({'error': str(ve), 'code': 400}), 400
            if bill < 0:
                return jsonify({'error': 'Bill không được âm', 'code': 400}), 400
            unit_price = to_money(bill / qty, 'Đơn giá')
        vat_rate = vat_override if vat_override is not None else Decimal(prod['rate'])

        order_code = next_code(cursor, 'SO', 'ORD')

        created_by = user_id_by_username(cursor, claims.get('sub'))
        cursor.execute("""
            INSERT INTO sales_order (code, customer_id, order_date, status, payment_method_code, created_by_user_id,
                                     requested_date)
            VALUES (%s, %s, %s, 'Pending', %s, %s, %s)
        """, (order_code, customer_pk, order_date, payment_code, created_by, requested_date))
        order_pk = cursor.lastrowid
        cursor.execute("""
            INSERT INTO sales_order_item (order_id, line_no, product_id, quantity, unit_price, vat_rate)
            VALUES (%s, 1, %s, %s, %s, %s)
        """, (order_pk, prod['id'], qty, unit_price, vat_rate))
        audit(cursor, 'ORDER_CREATED', entity_type='order', entity_id=order_code, to_status='Pending',
              detail=f'Customer={customer_code} Product={clean["ProductID"]} Qty={qty} Price={unit_price}')
        conn.commit()
        return jsonify({'message': 'Order added', 'OrderID': order_code}), 201

    except IntegrityError as e:
        conn.rollback()
        app.logger.warning(
            "ORDER CONFLICT | OrderID=%s | CustomerID=%s | ProductID=%s | Quantity=%s | Role=%s | errno=%s | %s",
            order_code, customer_code, clean.get('ProductID'), qty, role, e.errno, e.msg,
        )
        if e.errno == errorcode.ER_DUP_ENTRY:
            return jsonify({
                'error': 'Mã đơn hàng đã tồn tại. Vui lòng thử lại.',
                'code': 400,
                'error_code': 'DUPLICATE_ORDER_ID'
            }), 400
        return jsonify({
            'error': 'Dữ liệu đơn hàng không hợp lệ.',
            'code': 400,
            'error_code': 'INVALID_ORDER_DATA'
        }), 400

    except mysql.connector.Error:
        conn.rollback()
        raise           # handle_mysql_error: dữ liệu sai => 400, lỗi khác => 500

    except Exception as e:
        conn.rollback()
        app.logger.exception("ORDER UNEXPECTED ERROR | %s", e)
        return jsonify({'error': 'Lỗi hệ thống. Vui lòng thử lại.', 'code': 500}), 500

    finally:
        cursor.close()
        conn.close()

@app.route('/api/orders/<oid>', methods=['PUT'])
@limiter.limit("10 per minute")
def update_order(oid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}

    # Mass Assignment Protection: Status is strictly forbidden via PUT /orders/<oid>
    if 'Status' in d:
        return jsonify({
            'error': 'Trường Status không được phép cập nhật qua API này. Vui lòng sử dụng quy trình duyệt đơn.',
            'code': 400
        }), 400

    clean, err_msg = extract_whitelisted_fields(d, ORDER_ALLOWED_UPDATE)
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if 'OrderID' in clean and clean['OrderID'] != oid:
        return jsonify({'error': 'Không được phép thay đổi mã OrderID', 'code': 400}), 400

    for req_field in ('OrderDate', 'CustomerID', 'ProductID', 'Quantity'):
        if not clean.get(req_field):
            return jsonify({'error': f'Thiếu trường bắt buộc: {req_field}', 'code': 400}), 400

    try:
        qty = parse_int(clean.get('Quantity', 1) or 1)
    except (TypeError, ValueError):
        return jsonify({'error': 'Số lượng không hợp lệ', 'code': 400}), 400
    if qty < 1:
        return jsonify({'error': 'Số lượng phải lớn hơn 0', 'code': 400}), 400
    try:
        payment_code = payment_code_from_name(clean.get('PaymentMethod'))
        order_date = parse_iso_date(clean.get('OrderDate'), 'OrderDate')
        vat_override = parse_vat_rate(clean.get('VatRate')) if clean.get('VatRate') not in (None, '') else None
        bill_override = to_money(clean['Bill'], 'Bill') if clean.get('Bill') is not None else None
        requested_date = optional_date(clean.get('RequestedDate'), 'RequestedDate', order_date)
    except (ApiError, ValueError) as ve:
        return jsonify({'error': getattr(ve, 'message', str(ve)), 'code': 400}), 400
    if bill_override is not None and bill_override < 0:
        return jsonify({'error': 'Bill không được âm', 'code': 400}), 400

    conn = get_connection()
    conn.start_transaction(isolation_level=supply.ISOLATION)
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id, status FROM sales_order WHERE code=%s FOR UPDATE", (oid,))
        existing = cursor.fetchone()
        if not existing:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy đơn hàng', 'code': 404}), 404
        current_status = existing['status']
        # Chỉ sửa khi đơn còn Pending (chưa duyệt/xuất kho/lập hóa đơn)
        if current_status != 'Pending':
            conn.rollback()
            return jsonify({
                'error': f'Không thể sửa đơn hàng đã ở trạng thái {current_status}. Chỉ cho phép cập nhật khi đơn hàng đang ở trạng thái Pending.',
                'code': 400
            }), 400
        cursor.execute("SELECT COUNT(*) AS n FROM sales_order_item WHERE order_id=%s", (existing['id'],))
        if int(cursor.fetchone()['n']) > 1:
            conn.rollback()
            return jsonify({'error': 'Đơn có nhiều dòng hàng (từ yêu cầu mua) không sửa qua API này', 'code': 409}), 409

        customer_pk, blocked = active_customer_id(cursor, clean['CustomerID'])
        if blocked:
            conn.rollback()
            return blocked
        cursor.execute("""
            SELECT p.id, p.list_price, t.rate FROM product p JOIN tax_rate t ON t.id = p.tax_rate_id
            WHERE p.sku=%s AND p.deleted_at IS NULL
        """, (clean['ProductID'],))
        prod = cursor.fetchone()
        if not prod:
            conn.rollback()
            return jsonify({'error': 'Sản phẩm không tồn tại', 'code': 400}), 400
        unit_price = to_money(prod['list_price'], 'Đơn giá')
        if bill_override is not None:
            unit_price = to_money(bill_override / qty, 'Đơn giá')
        vat_rate = vat_override if vat_override is not None else Decimal(prod['rate'])

        cursor.execute("""
            UPDATE sales_order SET order_date=%s, customer_id=%s, payment_method_code=%s WHERE id=%s
        """, (order_date, customer_pk, payment_code, existing['id']))
        if 'RequestedDate' in clean:          # không gửi => giữ nguyên
            cursor.execute("UPDATE sales_order SET requested_date=%s WHERE id=%s", (requested_date, existing['id']))
        lines = supply.order_lines(cursor, existing['id'])
        product_ids = [l['product_id'] for l in lines] + [prod['id']]
        supply.lock_products(cursor, product_ids)
        if lines:      # giữ nguyên id dòng: lời hứa và PR thiếu hụt trỏ vào dòng này
            cursor.execute("""
                UPDATE sales_order_item SET product_id=%s, quantity=%s, unit_price=%s, vat_rate=%s WHERE id=%s
            """, (prod['id'], qty, unit_price, vat_rate, lines[0]['id']))
        else:
            cursor.execute("""
                INSERT INTO sales_order_item (order_id, line_no, product_id, quantity, unit_price, vat_rate)
                VALUES (%s, 1, %s, %s, %s, %s)
            """, (existing['id'], prod['id'], qty, unit_price, vat_rate))
        supply.recompute(cursor, product_ids, f'Đơn {oid} được sửa',
                         user_id_by_username(cursor, current_identity()))
        audit(cursor, 'ORDER_UPDATED', entity_type='order', entity_id=oid,
              from_status=current_status, to_status='Pending',
              detail=f'Customer={clean["CustomerID"]} Product={clean["ProductID"]} Qty={qty} Price={unit_price}')
        conn.commit()
    except IntegrityError:
        conn.rollback()
        return jsonify({'error': 'Không thể đổi khách hàng của đơn sinh từ yêu cầu mua', 'code': 409}), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Order updated'})

@app.route('/api/orders/<oid>', methods=['DELETE'])
@limiter.limit("10 per minute")
def delete_order(oid):
    err = admin_required()
    if err: return err
    conn = get_connection()
    conn.start_transaction(isolation_level=supply.ISOLATION)
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id, status, source_cpr_id FROM sales_order WHERE code=%s FOR UPDATE", (oid,))
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy đơn hàng', 'code': 404}), 404
        if row['status'] != 'Pending':
            conn.rollback()
            return jsonify({'error': 'Chỉ có thể xóa đơn hàng đang chờ duyệt (Pending)', 'code': 409}), 409
        product_ids = [l['product_id'] for l in supply.order_lines(cursor, row['id'])]
        supply.lock_products(cursor, product_ids)
        cursor.execute("DELETE FROM sales_order WHERE id=%s", (row['id'],))   # dòng đơn xóa theo (CASCADE)
        supply.recompute(cursor, product_ids, f'Đơn {oid} bị xóa', user_id_by_username(cursor, current_identity()))
        audit(cursor, 'ORDER_DELETED', entity_type='order', entity_id=str(oid)[:40])
        reopen_source_cpr(cursor, row.get('source_cpr_id'))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close(); conn.close()
    return jsonify({'message': 'Order deleted'})


def accept_order(cursor, order_pk, order_code, lines, user_id):
    """Duyệt đơn (D1): GIỮ hàng theo kho (chưa trừ tồn), lập hóa đơn chốt giá, ghi lời hứa giao từ tồn."""
    if not lines:
        raise ApiError('Đơn hàng không có dòng hàng', 409)
    try:
        supply.reserve_lines(cursor, lines, user_id)
    except supply.Shortage as e:
        raise ApiError(str(e), 409)
    cursor.execute("""
        SELECT subtotal, vat_total, grand_total FROM v_sales_order_total WHERE order_id=%s
    """, (order_pk,))
    totals = cursor.fetchone()
    invoice_no = next_code(cursor, 'INV', 'INV')
    cursor.execute("""
        INSERT INTO sales_invoice (invoice_no, order_id, issue_date, subtotal, vat_total, grand_total)
        VALUES (%s, %s, CURDATE(), %s, %s, %s)
    """, (invoice_no, order_pk, totals['subtotal'], totals['vat_total'], totals['grand_total']))
    cursor.execute("""
        SELECT r.order_item_id, w.code AS warehouse, r.quantity FROM stock_reservation r
        JOIN warehouse w ON w.id = r.warehouse_id
        JOIN sales_order_item i ON i.id = r.order_item_id
        WHERE i.order_id=%s AND r.status='Active' ORDER BY r.id
    """, (order_pk,))
    held = cursor.fetchall()
    for line in lines:
        stock = [{'warehouse': h['warehouse'], 'quantity': int(h['quantity'])}
                 for h in held if h['order_item_id'] == line['id']]
        supply.add_revision(cursor, supply.latest_promise(cursor, line['id']), line['id'], line['product_id'],
                            line['quantity'], {'date': date.today(), 'from_stock': int(line['quantity']),
                                               'from_po': 0, 'stock': stock, 'po': []},
                            'Đơn đã duyệt và giữ hàng', user_id)


def reverse_issue_for_order(cursor, order_pk, order_code, user_id):
    """Hủy đơn đã xuất kho: hoàn đúng SL đã xuất về đúng kho (theo sổ kho), hủy hóa đơn."""
    cursor.execute("""
        SELECT m.warehouse_id, m.product_id, -SUM(m.quantity_delta) AS qty
        FROM stock_movement m JOIN sales_shipment s ON m.reference_type='SalesShipment' AND m.reference_id = s.id
        WHERE s.order_id=%s AND m.movement_type='SalesIssue'
        GROUP BY m.warehouse_id, m.product_id
        HAVING -SUM(m.quantity_delta) > 0
    """, (order_pk,))
    for line in cursor.fetchall():
        lots = None
        if bins.tracking_mode(cursor, line['product_id']) != 'none':
            lots = [(r['lot_id'], int(r['quantity'])) for r in bins.issued_lots(cursor, order_pk, line['product_id'])
                    if r['warehouse_id'] == line['warehouse_id'] and r['quantity'] > 0] or None
        stock_change(cursor, line['product_id'], line['warehouse_id'], int(line['qty']), 'IssueReversal',
                     'SalesOrder', order_pk, f'Hoàn kho do hủy đơn {order_code}', user_id, lots=lots)
    cursor.execute("UPDATE sales_invoice SET status='Cancelled' WHERE order_id=%s AND status='Issued'", (order_pk,))


@app.route('/api/orders/<oid>/status', methods=['PATCH'])
@limiter.limit("10 per minute")
def update_order_status(oid):
    claims = get_jwt()
    role = claims.get("role")
    d = request.get_json(silent=True) or {}

    # Mass Assignment Whitelist check for PATCH
    allowed_patch_fields = {'Status', 'ReasonCode', 'Reason'} if d.get('Status') == 'Rejected' else {'Status'}
    extra_fields = set(d.keys()) - allowed_patch_fields
    if extra_fields:
        return jsonify({
            'error': f'Phát hiện trường không được phép (Mass Assignment): {", ".join(sorted(extra_fields))}',
            'code': 400
        }), 400

    new_status = d.get('Status')
    if new_status not in ('Accepted', 'Pending', 'Processing', 'Completed', 'Rejected', 'Cancelled'):
        return jsonify({'error': 'Trạng thái không hợp lệ (Pending/Accepted/Processing/Completed/Rejected/Cancelled)', 'code': 400}), 400

    reason_code = str(d.get('ReasonCode') or 'OTHER')
    reject_note = str(d.get('Reason') or '').strip()[:255] or None
    if new_status == 'Rejected' and reason_code not in demand.REJECT_CODES:
        return jsonify({'error': 'ReasonCode không hợp lệ: ' + '/'.join(demand.REJECT_CODES), 'code': 400}), 400
    # Phân quyền: khách hàng/tổ chức chỉ được hủy đơn của chính mình
    if role not in ('admin', 'customer', 'org_manager', 'org_staff'):
        return jsonify({'error': 'Forbidden: Không có quyền thao tác đơn hàng', 'code': 403}), 403
    if role != "admin" and new_status != "Cancelled":
        return jsonify({'error': 'Forbidden: Chỉ quản trị viên được duyệt/chuyển trạng thái đơn hàng', 'code': 403}), 403

    conn = get_connection()
    cursor = None
    try:
        # TOCTOU & Race Condition Prevention: Start explicit transaction
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)

        # Row-level locking on the target order
        cursor.execute("""
            SELECT o.id, o.status AS Status, cu.code AS CustomerCode, o.created_by_user_id AS CreatedByUserID,
                   o.source_cpr_id AS SourceCPRID, IF(cu.deleted_at IS NULL, cu.status, 'Inactive') AS CustomerStatus
            FROM sales_order o JOIN customer cu ON cu.id = o.customer_id WHERE o.code=%s FOR UPDATE
        """, (oid,))
        order = cursor.fetchone()
        if not order:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy đơn hàng', 'code': 404}), 404

        if role != 'admin':
            mine = claims_customer_code(claims)
            if not mine or order['CustomerCode'] != mine:
                conn.rollback()
                return jsonify({'error': 'Forbidden: Không có quyền thao tác trên đơn hàng này', 'code': 403}), 403

        # Idempotent check: trạng thái đã đúng yêu cầu thì không xử lý lại
        if new_status == order['Status']:
            conn.commit()
            return jsonify({'message': f'Đơn hàng đã ở trạng thái {new_status}'})

        # Hủy đơn đã duyệt (Accepted/Processing) phải hoàn kho => chỉ admin được làm.
        # Khách/tổ chức chỉ tự hủy khi đơn còn Pending (chưa trừ kho).
        allowed_transitions = {
            'Pending': {'Accepted', 'Rejected', 'Cancelled'},
            'Accepted': {'Processing', 'Completed', 'Cancelled'},
            'Processing': {'Completed', 'Cancelled'},
            'Rejected': set(),
            'Cancelled': set(),
            'Completed': set(),
        }
        if new_status not in allowed_transitions.get(order['Status'], set()):
            conn.rollback()
            return jsonify({
                'error': f'Không thể chuyển đơn từ {order["Status"]} sang {new_status}',
                'code': 409,
            }), 409
        if new_status == 'Cancelled' and order['Status'] != 'Pending' and role != 'admin':
            conn.rollback()
            return jsonify({
                'error': 'Forbidden: Đơn đã được duyệt, chỉ quản trị viên được hủy (kèm hoàn kho)',
                'code': 403,
            }), 403

        user_id = user_id_by_username(cursor, current_identity())
        lines = supply.order_lines(cursor, order['id'])
        product_ids = [l['product_id'] for l in lines]
        supply.lock_products(cursor, product_ids)
        if (new_status == 'Cancelled' and supply.has_reservations(cursor, order['id'])   # đơn cũ: hoàn kho như trước
                and has_dispatched(cursor, order['id'])):
            conn.rollback()
            return jsonify({'error': 'Đơn đã giao một phần: dùng "Đóng phần còn lại" thay vì hủy', 'code': 409}), 409
        if new_status == 'Completed' and open_shipments(cursor, order['id']):
            conn.rollback()
            return jsonify({'error': 'Còn đợt giao đang mở: xuất kho hoặc hủy các đợt đó trước', 'code': 409}), 409
        if new_status == 'Cancelled':
            if finance.paid_for_order(cursor, order['id']) > 0:
                conn.rollback()
                return jsonify({'error': 'Đơn đã thu tiền: hủy các bút toán thu trước khi hủy đơn', 'code': 409}), 409
            cancel_open_shipments(cursor, order['id'], user_id, 'Đơn bị hủy')
        # Hủy đơn đã duyệt: nhả phần đang giữ; đơn cũ (đã trừ kho lúc duyệt) thì hoàn đúng kho theo sổ kho.
        if new_status == 'Cancelled' and order['Status'] in ('Accepted', 'Processing'):
            cursor.execute("""
                SELECT 1 FROM sales_return WHERE order_id=%s AND status IN ('Pending','Approved','Received') LIMIT 1
            """, (order['id'],))
            if cursor.fetchone():
                conn.rollback()
                return jsonify({
                    'error': 'Đơn đã có yêu cầu trả hàng đang xử lý/đã nhận; không thể hủy đơn. Hãy xử lý trả hàng trước.',
                    'code': 409,
                }), 409
            if supply.has_reservations(cursor, order['id']):
                supply.close_reservations(cursor, order['id'], 'Released')
                cursor.execute("UPDATE sales_invoice SET status='Cancelled' WHERE order_id=%s AND status='Issued'",
                               (order['id'],))
            else:
                reverse_issue_for_order(cursor, order['id'], oid, user_id)

        # Chuyển sang Accepted: giữ hàng (Row-Level Locking), lập hóa đơn
        if new_status == 'Accepted':
            blocked = self_approval_response(order.get('CreatedByUserID'), user_id)
            if blocked:
                conn.rollback()
                return blocked
            if (order.get('CustomerStatus') or 'Active') != 'Active':
                conn.rollback()
                return jsonify({'error': 'Khách hàng đã ngừng hoạt động', 'code': 409}), 409
            accept_order(cursor, order['id'], oid, lines, user_id)
        if new_status == 'Completed' and supply.has_reservations(cursor, order['id']):
            ship_reserved_order(cursor, order['id'], oid, user_id)

        cursor.execute("UPDATE sales_order SET status=%s WHERE id=%s", (new_status, order['id']))
        if new_status == 'Rejected':
            cursor.execute("INSERT INTO sales_order_rejection (order_id, reason_code, note, rejected_by_user_id) "
                           "VALUES (%s, %s, %s, %s)", (order['id'], reason_code, reject_note, user_id))
        affected = []
        if new_status in ('Accepted', 'Cancelled', 'Rejected'):
            verb = {'Accepted': 'được duyệt và giữ hàng', 'Cancelled': 'bị hủy', 'Rejected': 'bị từ chối'}[new_status]
            affected = supply.recompute(cursor, product_ids, f'Đơn {oid} {verb}', user_id)
        if new_status in ('Cancelled', 'Rejected'):
            reopen_source_cpr(cursor, order.get('SourceCPRID'))
        audit(cursor, 'ORDER_STATUS_CHANGED', entity_type='order', entity_id=oid,
              from_status=order['Status'], to_status=new_status)
        conn.commit()
        body = {'message': 'Order status updated', 'OrderID': oid, 'Status': new_status}
        if role == 'admin':       # mã đơn của khách khác chỉ admin được thấy
            body['AffectedPromises'] = affected
        return jsonify(body)
    except ApiError as e:
        conn.rollback()
        return api_error_response(e)
    except ValueError as e:        # stock_change: tồn không đủ do đua với giao dịch khác
        conn.rollback()
        return jsonify({'error': str(e), 'code': 409}), 409
    except Exception as e:
        if conn:
            conn.rollback()
        app.logger.error("Error updating order status (TOCTOU guard): %s", str(e))
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


# ══════════════════════════════════════════════════════
#  PURCHASE REQUISITIONS
# ══════════════════════════════════════════════════════

def parse_line_items(raw_items, qty_key='Quantity', what='yêu cầu'):
    """Chuẩn hóa danh sách dòng hàng [{ProductID, Quantity}] -> [(sku, qty)]; ném ApiError nếu sai."""
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 50:
        raise ApiError('Items phải là danh sách 1-50 dòng hàng', 400)
    items, seen = [], set()
    for line_no, entry in enumerate(raw_items, start=1):
        if not isinstance(entry, dict):
            raise ApiError(f'Dòng hàng {line_no} không hợp lệ', 400)
        product_id = str(entry.get('ProductID') or '').strip()
        try:
            quantity = parse_int(entry.get(qty_key))
        except (TypeError, ValueError):
            raise ApiError(f'{qty_key} không hợp lệ ở dòng {line_no}', 400)
        if not product_id:
            raise ApiError(f'Thiếu ProductID ở dòng {line_no}', 400)
        if quantity < 1:
            raise ApiError(f'{qty_key} phải lớn hơn 0 ở dòng {line_no}', 400)
        if product_id in seen:
            raise ApiError(f'Sản phẩm {product_id} bị lặp trong {what}', 400)
        seen.add(product_id)
        items.append((product_id, quantity))
    return items


PR_SELECT = """
    SELECT pr.code AS PRID,
           (SELECT p.sku FROM purchase_requisition_item i JOIN product p ON p.id = i.product_id
             WHERE i.pr_id = pr.id ORDER BY i.line_no LIMIT 1) AS ProductID,
           (SELECT i.quantity FROM purchase_requisition_item i WHERE i.pr_id = pr.id ORDER BY i.line_no LIMIT 1) AS Quantity,
           ru.username AS RequestedBy, pr.status AS Status, pr.reason AS Reason, w.code AS WarehouseID,
           pr.requested_by_user_id AS CreatedByUserID, au.username AS ApprovedBy, pr.approved_at AS ApprovedAt,
           pr.created_at AS CreatedAt, pr.updated_at AS UpdatedAt,
           (SELECT COUNT(*) FROM purchase_requisition_item i WHERE i.pr_id = pr.id) AS ItemCount
    FROM purchase_requisition pr
    LEFT JOIN app_user ru ON ru.id = pr.requested_by_user_id
    LEFT JOIN app_user au ON au.id = pr.approved_by_user_id
    LEFT JOIN warehouse w ON w.id = pr.warehouse_id
"""


@app.route('/api/purchase-requisitions', methods=['GET'])
@limiter.limit("30 per minute")
def get_purchase_requisitions():
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(PR_SELECT + " ORDER BY pr.created_at DESC, pr.id DESC")
    data = cursor.fetchall()
    for row in data:
        cursor.execute("""
            SELECT i.line_no AS LineNo, p.sku AS ProductID, i.quantity AS Quantity, p.name AS ProductName,
                   (SELECT o.code FROM purchase_requisition_source x
                      JOIN sales_order_item oi ON oi.id = x.order_item_id
                      JOIN sales_order o ON o.id = oi.order_id WHERE x.pr_item_id = i.id) AS SourceOrderID,
                   u.code AS Unit, COALESCE((SELECT sp.unit_cost FROM supplier_product sp
                       WHERE sp.product_id = p.id AND sp.is_preferred = 1 LIMIT 1), p.list_price) AS UnitPrice
            FROM purchase_requisition_item i
            JOIN purchase_requisition pr ON pr.id = i.pr_id
            JOIN product p ON p.id = i.product_id
            JOIN unit_of_measure u ON u.id = p.uom_id
            WHERE pr.code=%s ORDER BY i.line_no
        """, (row['PRID'],))
        row['Items'] = cursor.fetchall()
        if row.get('ProductID'):
            row.setdefault('LegacyProductID', row['ProductID'])
    cursor.close(); conn.close()
    return jsonify(json_safe(data))


@app.route('/api/purchase-requisitions', methods=['POST'])
@limiter.limit("10 per minute")
def add_purchase_requisition():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(
        d, {'Items', 'ProductID', 'Quantity', 'Reason', 'WarehouseID', 'RequestedBy'}
    )
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    raw_items = clean.get('Items')
    if raw_items is None:
        raw_items = [{'ProductID': clean.get('ProductID'), 'Quantity': clean.get('Quantity')}]
    warehouse_code = str(clean.get('WarehouseID') or '').strip() or None
    reason = str(clean.get('Reason') or '').strip()[:255] or None

    conn = None
    cursor = None
    try:
        items = parse_line_items(raw_items, what='yêu cầu')
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        warehouse_pk = None
        if warehouse_code:
            warehouse_pk = id_of(cursor, 'warehouse', warehouse_code)
            if not warehouse_pk:
                conn.rollback()
                return jsonify({'error': 'Kho không tồn tại', 'code': 400}), 400
        product_pks = []
        for sku, _ in items:
            cursor.execute("SELECT id FROM product WHERE sku=%s AND deleted_at IS NULL", (sku,))
            row = cursor.fetchone()
            if not row:
                conn.rollback()
                return jsonify({'error': f'Sản phẩm {sku} không tồn tại', 'code': 400}), 400
            product_pks.append(row['id'])

        # Người yêu cầu = người đang đăng nhập (v2: khóa ngoại tới app_user, không còn tên tự do)
        requester = user_id_by_username(cursor, get_jwt().get('sub'))
        prid = next_code(cursor, 'PR', 'PR')
        cursor.execute("""
            INSERT INTO purchase_requisition (code, warehouse_id, requested_by_user_id, status, reason)
            VALUES (%s, %s, %s, 'Pending_Approval', %s)
        """, (prid, warehouse_pk, requester, reason))
        pr_pk = cursor.lastrowid
        for line_no, ((sku, quantity), product_pk) in enumerate(zip(items, product_pks), start=1):
            cursor.execute("""
                INSERT INTO purchase_requisition_item (pr_id, line_no, product_id, quantity)
                VALUES (%s, %s, %s, %s)
            """, (pr_pk, line_no, product_pk, quantity))
        approvals.submit(cursor, 'PR', pr_pk, requester)
        audit(cursor, 'PR_CREATED', entity_type='pr', entity_id=str(prid)[:40])
        conn.commit()
        return jsonify({
            'message': 'Đã tạo yêu cầu mua hàng',
            'PRID': prid,
            'ItemCount': len(items),
        }), 201
    except ApiError as e:
        if conn: conn.rollback()
        return api_error_response(e)
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/api/purchase-requisitions/<prid>/status', methods=['PATCH'])
@limiter.limit("20 per minute")
def update_purchase_requisition_status(prid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    extra_fields = set(d.keys()) - {'Status'}
    if extra_fields:
        return jsonify({'error': f'Phát hiện trường không được phép (Mass Assignment): {", ".join(sorted(extra_fields))}', 'code': 400}), 400
    new_status = d.get('Status')
    if new_status not in ('Approved', 'Rejected', 'Cancelled'):
        return jsonify({'error': 'Trạng thái không hợp lệ (Approved/Rejected/Cancelled)', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, status, requested_by_user_id FROM purchase_requisition WHERE code=%s FOR UPDATE",
                       (prid,))
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy yêu cầu mua hàng', 'code': 404}), 404
        if row['status'] == new_status:
            audit(cursor, 'PR_STATUS_CHANGED', entity_type='pr', entity_id=str(prid)[:40])
            conn.commit()
            return jsonify({'message': f'Yêu cầu mua đã ở trạng thái {new_status}'})
        if row['status'] not in ('Pending_Approval', 'Draft'):
            conn.rollback()
            return jsonify({'error': f'Không thể duyệt yêu cầu ở trạng thái {row["status"]}', 'code': 409}), 409
        instance = approvals.latest(cursor, 'PR', row['id'], lock=True)
        if new_status == 'Cancelled':
            approvals.cancel(cursor, 'PR', row['id'])
        elif instance and instance['status'] == 'Returned':
            conn.rollback()
            return jsonify({'error': 'Yêu cầu đã bị trả lại: người tạo cần sửa và trình lại (hoặc hủy)', 'code': 409}), 409
        elif instance and instance['status'] == 'Pending':
            # có quy trình: nút Duyệt/Từ chối cũ quyết định bước hiện tại
            state, step_no, total = approvals.decide(
                cursor, instance, 'Approve' if new_status == 'Approved' else 'Reject',
                user_id_by_username(cursor, current_identity()),
                None if new_status == 'Approved' else 'Từ chối từ danh sách yêu cầu mua')
            if state == 'Pending':
                audit(cursor, 'APPROVAL_STEP', entity_type='pr', entity_id=str(prid)[:40], detail=f'Step {step_no}/{total}')
                conn.commit()
                return jsonify({'message': f'Đã duyệt bước {step_no}/{total}, chờ bước tiếp', 'PRID': prid,
                                'Status': row['status']})
        if new_status == 'Approved':
            approver = user_id_by_username(cursor, current_identity())
            blocked = self_approval_response(row.get('requested_by_user_id'), approver)
            if blocked:
                conn.rollback()
                return blocked
            cursor.execute("""
                UPDATE purchase_requisition SET status='Approved', approved_by_user_id=%s, approved_at=NOW()
                WHERE id=%s
            """, (approver, row['id']))
        else:
            cursor.execute("UPDATE purchase_requisition SET status=%s WHERE id=%s", (new_status, row['id']))
        audit(cursor, 'PR_STATUS_CHANGED', entity_type='pr', entity_id=str(prid)[:40],
              from_status=row['status'], to_status=new_status)
        conn.commit()
        return jsonify({'message': 'Cập nhật trạng thái yêu cầu mua hàng thành công', 'PRID': prid, 'Status': new_status})
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# ══════════════════════════════════════════════════════
#  PURCHASE ORDERS
# ══════════════════════════════════════════════════════

# v1 có trạng thái 'Sent' (đã gửi NCC): v2 giữ 'Ordered' + sent_at; API vẫn hiển thị 'Sent'.
PO_STATUS_SQL = "CASE WHEN po.status='Ordered' AND po.sent_at IS NOT NULL THEN 'Sent' ELSE po.status END"

PO_SELECT = f"""
    SELECT po.code AS POID, pr.code AS PRID, s.code AS SupplierID,
           (SELECT p.sku FROM purchase_order_item i JOIN product p ON p.id = i.product_id
             WHERE i.po_id = po.id ORDER BY i.line_no LIMIT 1) AS ProductID,
           (SELECT i.quantity FROM purchase_order_item i WHERE i.po_id = po.id ORDER BY i.line_no LIMIT 1) AS Quantity,
           (SELECT i.unit_price FROM purchase_order_item i WHERE i.po_id = po.id ORDER BY i.line_no LIMIT 1) AS UnitPrice,
           t.subtotal AS TotalAmount, {PO_STATUS_SQL} AS Status, po.order_date AS OrderDate,
           po.expected_date AS ExpectedDate, w.code AS WarehouseID, t.vat_total AS TaxAmount,
           po.shipping_fee AS ShippingFee, po.note AS Notes, po.sent_at AS SentAt,
           po.created_by_user_id AS CreatedByUserID, po.created_at AS CreatedAt,
           s.name AS SupplierName,
           (SELECT p.name FROM purchase_order_item i JOIN product p ON p.id = i.product_id
             WHERE i.po_id = po.id ORDER BY i.line_no LIMIT 1) AS ProductName,
           (SELECT u.code FROM purchase_order_item i JOIN product p ON p.id = i.product_id
             JOIN unit_of_measure u ON u.id = p.uom_id WHERE i.po_id = po.id ORDER BY i.line_no LIMIT 1) AS Unit,
           ru.username AS RequestedBy,
           t.line_count AS ItemCount,
           (SELECT COALESCE(SUM(i.quantity), 0) FROM purchase_order_item i WHERE i.po_id = po.id) AS TotalQuantity,
           (SELECT COALESCE(SUM(r.received_qty), 0) FROM v_po_item_received r WHERE r.po_id = po.id) AS ReceivedQuantity
    FROM purchase_order po
    JOIN supplier s ON s.id = po.supplier_id
    JOIN v_purchase_order_total t ON t.po_id = po.id
    LEFT JOIN purchase_requisition pr ON pr.id = po.pr_id
    LEFT JOIN app_user ru ON ru.id = pr.requested_by_user_id
    LEFT JOIN warehouse w ON w.id = po.warehouse_id
"""


@app.route('/api/purchase-orders', methods=['GET'])
@limiter.limit("30 per minute")
def get_purchase_orders():
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(PO_SELECT + " ORDER BY po.order_date DESC, po.id DESC")
    data = cursor.fetchall()
    today = date.today()
    cursor.execute("SELECT po.code AS POID, c.reason, c.closed_at FROM purchase_order_closure c "
                   "JOIN purchase_order po ON po.id = c.po_id")
    closures = {r['POID']: r for r in cursor.fetchall()}
    cursor.execute(supply.PO_LINE_SQL)
    states = {}
    for r in cursor.fetchall():
        states[(r['po_code'], r['line_no'])] = supply.po_line_state(r, today)
    cursor.execute("SELECT DISTINCT po.code AS POID, po.id AS PoPk FROM po_supplier_response r "
                   "JOIN purchase_order po ON po.id = r.po_id")
    answered = {r['POID']: r['PoPk'] for r in cursor.fetchall()}
    responses = po_responses(cursor, list(answered.values()))
    for row in data:
        cursor.execute("""
            SELECT i.line_no AS LineNo, p.sku AS ProductID, i.quantity AS Quantity, i.unit_price AS UnitPrice,
                   i.line_net AS LineTotal, r.received_qty AS ReceivedQuantity, p.name AS ProductName,
                   u.code AS Unit
            FROM purchase_order_item i
            JOIN purchase_order po ON po.id = i.po_id
            JOIN v_po_item_received r ON r.po_item_id = i.id
            JOIN product p ON p.id = i.product_id
            JOIN unit_of_measure u ON u.id = p.uom_id
            WHERE po.code=%s ORDER BY i.line_no
        """, (row['POID'],))
        row['Items'] = cursor.fetchall()
        open_dates, all_dates = [], []
        for item in row['Items']:
            outstanding, due, reason = states[(row['POID'], item['LineNo'])]
            item['ExpectedDate'] = due
            item['ExcludedFromATP'] = reason if outstanding > 0 else None
            all_dates.append(due)
            if outstanding > 0:
                open_dates.append(due)
        dates = open_dates or all_dates
        if dates:           # ngày chung = dòng về muộn nhất; còn dòng chưa có ngày thì chưa biết
            row['ExpectedDate'] = None if None in dates else max(dates)
        closure = closures.get(row['POID'])
        row['ClosedShort'] = bool(closure)
        row['CloseReason'] = closure['reason'] if closure else None
        answers = responses.get(answered.get(row['POID']), [])
        row['SupplierConfirmation'] = confirmation_of(answers)
        row['PendingProposals'] = sum(1 for r in answers if is_pending_proposal(r))
    cursor.close(); conn.close()
    return jsonify(json_safe(data))


def purchase_price(cursor, supplier_pk, product_pk, list_price, requested, line_no):
    """K11: (đơn giá mua, nguồn). Ưu tiên giá người dùng nhập, rồi unit_cost của NCC; chỉ khi chưa có
    giá mua mới lùi về giá niêm yết và báo rõ 'ListPrice'."""
    source = 'Request'
    if requested in (None, ''):
        cursor.execute("SELECT unit_cost FROM supplier_product WHERE supplier_id=%s AND product_id=%s",
                       (supplier_pk, product_pk))
        row = cursor.fetchone()
        if row and row['unit_cost'] is not None:
            requested, source = row['unit_cost'], 'SupplierCost'
        else:
            requested, source = list_price or 0, 'ListPrice'
    try:
        price = to_money(requested, 'UnitPrice')
    except (TypeError, ValueError):
        raise ApiError(f'UnitPrice không hợp lệ ở dòng {line_no}', 400)
    if price < 0:
        raise ApiError(f'UnitPrice không được âm ở dòng {line_no}', 400)
    return price, source


def insert_purchase_order(cursor, lines, *, supplier_pk, pr_pk, warehouse_pk, order_date, expected_date,
                          shipping_fee, note, line_dates=None):
    """Ghi đơn mua và các dòng (chưa gửi) trong giao dịch hiện tại. Trả (mã, khóa nội bộ)."""
    poid = next_code(cursor, 'PO', 'PO')
    cursor.execute("""
        INSERT INTO purchase_order (code, supplier_id, pr_id, warehouse_id, order_date, expected_date,
                                    status, shipping_fee, note, created_by_user_id)
        VALUES (%s, %s, %s, %s, %s, %s, 'Ordered', %s, %s, %s)
    """, (poid, supplier_pk, pr_pk, warehouse_pk, order_date, expected_date, shipping_fee, note,
          creator := user_id_by_username(cursor, get_jwt().get('sub'))))
    po_pk = cursor.lastrowid
    for line_no, line in enumerate(lines, start=1):
        cursor.execute("""
            INSERT INTO purchase_order_item (po_id, line_no, product_id, quantity, unit_price, vat_rate,
                                             expected_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (po_pk, line_no, line['product_id'], line['Quantity'], line['UnitPrice'], line['vat'],
              (line_dates or {}).get(line['sku'])))
    approvals.submit(cursor, 'PO', po_pk, creator)
    return poid, po_pk


@app.route('/api/purchase-orders', methods=['POST'])
@limiter.limit("10 per minute")
def add_purchase_order():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(
        d, {'PRID', 'SupplierID', 'ProductID', 'Quantity', 'UnitPrice', 'OrderDate',
            'ExpectedDate', 'WarehouseID', 'TaxAmount', 'ShippingFee', 'Notes', 'Items'}
    )
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    supplier_code = str(clean.get('SupplierID') or '').strip()
    if not supplier_code:
        return jsonify({'error': 'Thiếu trường bắt buộc: SupplierID', 'code': 400}), 400
    if clean.get('Items') is not None and not isinstance(clean['Items'], list):
        return jsonify({'error': 'Items phải là danh sách 1-50 dòng hàng', 'code': 400}), 400
    try:
        order_date = parse_iso_date(clean.get('OrderDate') or date.today().isoformat(), 'OrderDate')
        expected_date = parse_iso_date(clean.get('ExpectedDate'), 'ExpectedDate') if clean.get('ExpectedDate') else None
        line_dates = {}
        for entry in clean.get('Items') or []:
            if isinstance(entry, dict) and entry.get('ExpectedDate'):
                line_dates[str(entry.get('ProductID') or '').strip()] = optional_date(
                    entry['ExpectedDate'], 'ExpectedDate', order_date)
    except ValueError as e:
        return jsonify({'error': str(e), 'code': 400}), 400
    if expected_date and expected_date < order_date:
        return jsonify({'error': 'ExpectedDate không được trước OrderDate', 'code': 400}), 400
    warehouse_code = str(clean.get('WarehouseID') or '').strip() or None
    try:
        shipping_fee = to_money(clean.get('ShippingFee') or 0, 'ShippingFee')
    except (TypeError, ValueError):
        return jsonify({'error': 'ShippingFee không hợp lệ', 'code': 400}), 400
    if shipping_fee < 0:
        return jsonify({'error': 'ShippingFee không được âm', 'code': 400}), 400
    # TaxAmount do client gửi bị bỏ qua: VAT được tính theo thuế suất của từng sản phẩm
    notes = str(clean.get('Notes') or '').strip()[:255] or None

    prcode = str(clean.get('PRID') or '').strip()
    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM supplier WHERE code=%s AND status='Active' AND deleted_at IS NULL FOR UPDATE",
                       (supplier_code,))
        found = cursor.fetchone()
        if not found:
            conn.rollback()
            return jsonify({'error': 'Nhà cung cấp không tồn tại hoặc đã ngừng hoạt động', 'code': 400}), 400
        supplier_pk = found['id']
        warehouse_pk = None
        if warehouse_code:
            warehouse_pk = id_of(cursor, 'warehouse', warehouse_code)
            if not warehouse_pk:
                conn.rollback()
                return jsonify({'error': 'Kho không tồn tại', 'code': 400}), 400

        pr_pk = None
        lines = []          # {product_id, sku, Quantity, UnitPrice, vat}
        if prcode:
            cursor.execute("SELECT id, status FROM purchase_requisition WHERE code=%s FOR UPDATE", (prcode,))
            pr = cursor.fetchone()
            if not pr:
                conn.rollback()
                return jsonify({'error': 'Không tìm thấy yêu cầu mua hàng', 'code': 404}), 404
            if pr['status'] != 'Approved':
                conn.rollback()
                return jsonify({'error': 'Chỉ có thể tạo đơn mua từ yêu cầu đã duyệt', 'code': 409}), 409
            pr_pk = pr['id']
            cursor.execute("SELECT 1 FROM purchase_order WHERE pr_id=%s AND status <> 'Cancelled' LIMIT 1", (pr_pk,))
            if cursor.fetchone():
                conn.rollback()
                return jsonify({'error': 'Yêu cầu mua hàng này đã có đơn mua', 'code': 409}), 409
            cursor.execute("""
                SELECT i.product_id, p.sku, i.quantity, p.list_price, t.rate
                FROM purchase_requisition_item i
                JOIN product p ON p.id = i.product_id JOIN tax_rate t ON t.id = p.tax_rate_id
                WHERE i.pr_id=%s ORDER BY i.line_no
            """, (pr_pk,))
            pr_items = cursor.fetchall()
            if not pr_items:
                conn.rollback()
                return jsonify({'error': 'Yêu cầu mua không có dòng hàng', 'code': 409}), 409
            # Giá thương lượng theo dòng (số lượng luôn theo PR): Items[{ProductID, UnitPrice}]
            prices = {str(e.get('ProductID') or '').strip(): e.get('UnitPrice') for e in clean.get('Items') or []}
            if len(pr_items) == 1 and clean.get('Items') is None:
                prices = {pr_items[0]['sku']: clean.get('UnitPrice')}
            unknown = set(prices) - {r['sku'] for r in pr_items}
            if unknown:
                conn.rollback()
                return jsonify({'error': f'Sản phẩm không thuộc yêu cầu mua: {", ".join(sorted(unknown))}',
                                'code': 400}), 400
            for line_no, r in enumerate(pr_items, start=1):
                unit_price, source = purchase_price(cursor, supplier_pk, r['product_id'], r['list_price'],
                                                    prices.get(r['sku']), line_no)
                lines.append({'product_id': r['product_id'], 'sku': r['sku'], 'Quantity': int(r['quantity']),
                              'UnitPrice': unit_price, 'PriceSource': source, 'vat': r['rate']})
        else:
            raw_items = clean.get('Items')
            if raw_items is None:
                raw_items = [{'ProductID': clean.get('ProductID'), 'Quantity': clean.get('Quantity'),
                              'UnitPrice': clean.get('UnitPrice')}]
            parsed = parse_line_items(raw_items, what='đơn mua')
            price_by_sku = {str(e.get('ProductID') or '').strip(): e.get('UnitPrice') for e in raw_items}
            for line_no, (sku, quantity) in enumerate(parsed, start=1):
                cursor.execute("""
                    SELECT p.id, p.list_price, t.rate FROM product p JOIN tax_rate t ON t.id = p.tax_rate_id
                    WHERE p.sku=%s AND p.deleted_at IS NULL
                """, (sku,))
                prod = cursor.fetchone()
                if not prod:
                    conn.rollback()
                    return jsonify({'error': f'Sản phẩm {sku} không tồn tại', 'code': 400}), 400
                unit_price, source = purchase_price(cursor, supplier_pk, prod['id'], prod['list_price'],
                                                    price_by_sku.get(sku), line_no)
                lines.append({'product_id': prod['id'], 'sku': sku, 'Quantity': quantity,
                              'UnitPrice': unit_price, 'PriceSource': source, 'vat': prod['rate']})

        poid, po_pk = insert_purchase_order(
            cursor, lines, supplier_pk=supplier_pk, pr_pk=pr_pk, warehouse_pk=warehouse_pk, order_date=order_date,
            expected_date=expected_date, shipping_fee=shipping_fee, note=notes, line_dates=line_dates)
        if pr_pk:
            cursor.execute("UPDATE purchase_requisition SET status='Converted' WHERE id=%s", (pr_pk,))
        audit(cursor, 'PO_CREATED', entity_type='po', entity_id=str(poid)[:40])
        cursor.execute("SELECT subtotal, grand_total FROM v_purchase_order_total WHERE po_id=%s", (po_pk,))
        totals = cursor.fetchone()
        conn.commit()
        return jsonify({
            'message': 'Đã tạo đơn mua hàng',
            'POID': poid,
            'TotalAmount': float(totals['subtotal']),
            'ItemCount': len(lines),
            'GrandTotal': float(totals['grand_total']),
            'Lines': [{'ProductID': l['sku'], 'Quantity': l['Quantity'], 'UnitPrice': float(l['UnitPrice']),
                       'PriceSource': l['PriceSource']} for l in lines],
        }), 201
    except ApiError as e:
        if conn: conn.rollback()
        return api_error_response(e)
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def lock_po_products(cursor, po_pk):
    cursor.execute("SELECT product_id FROM purchase_order_item WHERE po_id=%s", (po_pk,))
    product_ids = [r['product_id'] for r in cursor.fetchall()]
    supply.lock_products(cursor, product_ids)
    return product_ids


@app.route('/api/purchase-orders/<poid>/receipts', methods=['GET'])
@limiter.limit("30 per minute")
def get_purchase_order_receipts(poid):
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    po_pk = id_of(cursor, 'purchase_order', poid)
    if not po_pk:
        cursor.close(); conn.close()
        return jsonify({'error': 'Không tìm thấy đơn mua hàng', 'code': 404}), 404
    cursor.execute("""
        SELECT g.code AS GRNID, po.code AS POID, w.code AS WarehouseID, ru.username AS ReceivedBy,
               g.received_at AS ReceivedAt, g.note AS Notes, g.status AS Status, w.name AS WarehouseName
        FROM goods_receipt g
        JOIN purchase_order po ON po.id = g.po_id
        JOIN warehouse w ON w.id = g.warehouse_id
        LEFT JOIN app_user ru ON ru.id = g.received_by_user_id
        WHERE g.po_id=%s ORDER BY g.received_at DESC, g.id DESC
    """, (po_pk,))
    receipts = cursor.fetchall()
    for receipt in receipts:
        cursor.execute("""
            SELECT pi.line_no AS LineNo, p.sku AS ProductID, i.quantity AS QuantityReceived,
                   p.name AS ProductName, u.code AS Unit
            FROM goods_receipt_item i
            JOIN goods_receipt g ON g.id = i.grn_id
            JOIN purchase_order_item pi ON pi.id = i.po_item_id
            JOIN product p ON p.id = pi.product_id
            JOIN unit_of_measure u ON u.id = p.uom_id
            WHERE g.code=%s ORDER BY pi.line_no
        """, (receipt['GRNID'],))
        receipt['Items'] = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(receipts))


LOT_CODE = re.compile(r'^[A-Za-z0-9._\-/]{1,64}$')


def receipt_lots(cursor, line, raw, total):
    """Kiểm tra Lots của một dòng nhận, tạo lô và trả về [[lot_id, số lượng]]."""
    sku, serial = line['sku'], line['tracking_mode'] == 'serial'
    if not isinstance(raw, list) or not raw:
        raise ApiError(f'Sản phẩm {sku} cần khai Lots (mã lô/serial)', 400)
    parsed, seen = [], set()
    for entry in raw:
        entry = entry if isinstance(entry, dict) else {}
        code = str(entry.get('Code') or '').strip()
        if not LOT_CODE.match(code) or code.upper() in seen:
            raise ApiError(f'{sku}: mã lô/serial thiếu, sai định dạng hoặc bị lặp', 400)
        seen.add(code.upper())
        try:
            quantity = parse_int(entry.get('Quantity', 1 if serial else None))
        except (TypeError, ValueError):
            raise ApiError(f'{sku}: số lượng của {code} không hợp lệ', 400)
        if quantity < 1 or (serial and quantity != 1):
            raise ApiError(f'{sku}: ' + ('mỗi serial là đúng 1 đơn vị' if serial else 'số lượng lô phải > 0'), 400)
        expiry = None
        if line['has_expiry']:
            try:
                expiry = date.fromisoformat(str(entry.get('ExpiryDate') or ''))
            except ValueError:
                raise ApiError(f'{sku}: cần ExpiryDate (YYYY-MM-DD) cho {code}', 400)
            if expiry < date.today():
                raise ApiError(f'{sku}: {code} đã hết hạn, không nhận', 400)
        parsed.append((code, quantity, expiry))
    if sum(q for _, q, _ in parsed) != total:
        raise ApiError(f'{sku}: tổng theo lô phải bằng số lượng nhận ({total})', 400)

    lots = []
    for code, quantity, expiry in parsed:
        cursor.execute("SELECT id, expiry_date FROM lot WHERE product_id=%s AND code=%s FOR UPDATE",
                       (line['product_id'], code))
        found = cursor.fetchone()
        if found and serial:
            raise ApiError(f'{sku}: serial {code} đã tồn tại', 409)
        if found and found['expiry_date'] != expiry:
            raise ApiError(f'{sku}: lô {code} đã có với hạn dùng khác', 409)
        lot_id = found['id'] if found else None
        if not found:
            cursor.execute("INSERT INTO lot (product_id, code, expiry_date) VALUES (%s, %s, %s)",
                           (line['product_id'], code, expiry))
            lot_id = cursor.lastrowid
        lots.append([lot_id, quantity])
    return lots


def pop_lots(queue, quantity):
    """Cắt `quantity` đơn vị khỏi hàng đợi lô (một sản phẩm có thể nằm trên nhiều dòng PO)."""
    taken = []
    while quantity:
        part = min(quantity, queue[0][1])
        taken.append((queue[0][0], part))
        queue[0][1] -= part
        quantity -= part
        if not queue[0][1]:
            queue.pop(0)
    return taken


def post_goods_receipt(cursor, po, requested_warehouse, receive_lines, note, user_id):
    """Ghi một phiếu nhận hàng (GRN) cho PO đã khóa: tạo dòng nhận gắn đúng DÒNG PO, nhập kho qua sổ kho
    và cập nhật trạng thái PO. `receive_lines` = None => nhận hết phần còn lại.
    Trả về (grn_code, new_status, warehouse_code, kết quả từng dòng). Ném ApiError nếu vi phạm nghiệp vụ."""
    if po['status'] == 'Received':
        raise ApiError('Đơn mua đã nhận đủ hàng', 409)
    if po['status'] in ('Cancelled', 'Draft'):
        raise ApiError(f'Không thể nhận hàng cho đơn ở trạng thái {po["status"]}', 409)
    approvals.require_approved(cursor, 'PO', po['id'])

    cursor.execute("""
        SELECT i.id, i.line_no, i.product_id, p.sku, p.tracking_mode, p.has_expiry, r.outstanding_qty
        FROM purchase_order_item i
        JOIN v_po_item_received r ON r.po_item_id = i.id
        JOIN product p ON p.id = i.product_id
        WHERE i.po_id=%s ORDER BY i.line_no FOR UPDATE
    """, (po['id'],))
    po_lines = [l for l in cursor.fetchall()]
    if not po_lines:
        raise ApiError('Đơn mua không có dòng hàng để nhận', 409)
    open_lines = [l for l in po_lines if int(l['outstanding_qty']) > 0]
    if not open_lines:
        raise ApiError('Đơn mua đã nhận đủ hàng', 409)

    lot_entries = {}                      # sku -> (dòng PO, Lots đã gửi, tổng số nhận)
    if receive_lines is None:
        if any(l.get('tracking_mode', 'none') != 'none' for l in open_lines):
            raise ApiError('Đơn có hàng theo dõi lô/serial: hãy nhận từng dòng và khai Lots', 400)
        allocations = [(l, int(l['outstanding_qty'])) for l in open_lines]
    else:
        remaining_by_sku = {}
        for l in open_lines:
            remaining_by_sku[l['sku']] = remaining_by_sku.get(l['sku'], 0) + int(l['outstanding_qty'])
        allocations, seen = [], set()
        for idx, entry in enumerate(receive_lines, start=1):
            if not isinstance(entry, dict):
                raise ApiError(f'Dòng nhận {idx} không hợp lệ', 400)
            sku = str(entry.get('ProductID') or '').strip()
            if not sku:
                raise ApiError(f'Thiếu ProductID ở dòng {idx}', 400)
            if sku in seen:
                raise ApiError(f'Sản phẩm {sku} bị lặp', 400)
            seen.add(sku)
            if sku not in remaining_by_sku:
                raise ApiError(f'Sản phẩm {sku} không thuộc đơn hoặc đã nhận đủ', 400)
            try:
                qty = parse_int(entry.get('QuantityReceived'))
            except (TypeError, ValueError):
                raise ApiError(f'QuantityReceived không hợp lệ ở dòng {idx}', 400)
            if qty < 1 or qty > remaining_by_sku[sku]:
                raise ApiError(f'Số lượng nhận của {sku} phải trong khoảng 1-{remaining_by_sku[sku]}', 400)
            line = next(l for l in open_lines if l['sku'] == sku)
            if line.get('tracking_mode', 'none') != 'none':
                lot_entries[sku] = (line, entry.get('Lots'), qty)
            elif entry.get('Lots'):
                raise ApiError(f'Sản phẩm {sku} không theo dõi lô', 400)
            for l in open_lines:           # phân bổ lần lượt vào các dòng PO của sản phẩm
                if l['sku'] != sku or qty == 0:
                    continue
                take = min(qty, int(l['outstanding_qty']))
                allocations.append((l, take))
                qty -= take

    warehouse_pk = None
    if requested_warehouse:
        warehouse_pk = id_of(cursor, 'warehouse', requested_warehouse)
        if not warehouse_pk:
            raise ApiError('Kho nhận hàng không tồn tại', 400)
    else:
        warehouse_pk = po.get('warehouse_id')
    if not warehouse_pk:
        cursor.execute("""
            SELECT warehouse_id FROM stock_balance WHERE product_id=%s ORDER BY on_hand DESC LIMIT 1
        """, (allocations[0][0]['product_id'],))
        row = cursor.fetchone()
        warehouse_pk = row['warehouse_id'] if row else None
    if not warehouse_pk:
        raise ApiError('Không xác định được kho nhận hàng', 409)
    cursor.execute("SELECT code FROM warehouse WHERE id=%s AND deleted_at IS NULL", (warehouse_pk,))
    wrow = cursor.fetchone()
    if not wrow:
        raise ApiError('Kho nhận hàng không tồn tại', 400)

    lot_queues = {sku: receipt_lots(cursor, *entry) for sku, entry in lot_entries.items()}
    grn_code = next_code(cursor, 'GRN', 'GRN')
    cursor.execute("""
        INSERT INTO goods_receipt (code, po_id, warehouse_id, received_by_user_id, note, status)
        VALUES (%s, %s, %s, %s, %s, 'Posted')
    """, (grn_code, po['id'], warehouse_pk, user_id, note))
    grn_pk = cursor.lastrowid
    results = []
    for line, qty in allocations:
        cursor.execute("""
            INSERT INTO goods_receipt_item (grn_id, po_id, po_item_id, quantity) VALUES (%s, %s, %s, %s)
        """, (grn_pk, po['id'], line['id'], qty))
        res = stock_change(cursor, line['product_id'], warehouse_pk, qty, 'GoodsReceipt', 'GoodsReceipt',
                           grn_pk, f'Nhận hàng theo GRN {grn_code} cho PO {po["code"]}', user_id,
                           lots=pop_lots(lot_queues[line['sku']], qty) if line['sku'] in lot_queues else None)
        results.append({'ProductID': line['sku'], 'QuantityReceived': qty,
                        'InventoryID': str(res['BalanceID']),
                        'OldQuantity': res['OldQuantity'], 'NewQuantity': res['NewQuantity'],
                        'AdjustmentID': res['MovementID']})

    cursor.execute("SELECT COALESCE(SUM(outstanding_qty), 0) AS left_qty FROM v_po_item_received WHERE po_id=%s", (po['id'],))
    new_status = 'Received' if int(cursor.fetchone()['left_qty']) <= 0 else 'Partially_Received'
    cursor.execute("UPDATE purchase_order SET status=%s WHERE id=%s", (new_status, po['id']))
    return grn_code, new_status, wrow['code'], results


@app.route('/api/purchase-orders/<poid>/receipts', methods=['POST'])
@limiter.limit("10 per minute")
def create_goods_receipt(poid):
    """Create a GRN: stock in received quantities, update PO line/header status."""
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'WarehouseID', 'Notes', 'Items'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    requested_warehouse = str(clean.get('WarehouseID') or '').strip() or None
    notes = str(clean.get('Notes') or '').strip()[:255] or None
    raw_items = clean.get('Items')
    if raw_items is not None and (not isinstance(raw_items, list) or not raw_items):
        return jsonify({'error': 'Items phải là danh sách dòng hàng nhận', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, code, status, warehouse_id FROM purchase_order WHERE code=%s FOR UPDATE", (poid,))
        po = cursor.fetchone()
        if not po:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy đơn mua hàng', 'code': 404}), 404
        old_status = po['status']
        product_ids = lock_po_products(cursor, po['id'])
        grn_code, new_status, warehouse_code, results = post_goods_receipt(
            cursor, po, requested_warehouse, raw_items, notes, user_id_by_username(cursor, current_identity()))
        supply.recompute(cursor, product_ids, f'Nhận hàng {grn_code} của PO {poid}',
                         user_id_by_username(cursor, current_identity()))
        audit(cursor, 'GRN_POSTED', entity_type='po', entity_id=poid, from_status=old_status,
              to_status=new_status,
              detail=f'GRN={grn_code} Warehouse={warehouse_code} Lines=' +
                     ','.join(f"{l['ProductID']}x{l['QuantityReceived']}" for l in results))
        conn.commit()
        return jsonify({
            'message': 'Đã tạo phiếu nhận hàng',
            'GRNID': grn_code,
            'POID': poid,
            'Status': new_status,
            'WarehouseID': warehouse_code,
            'Lines': json_safe(results),
        }), 201
    except ApiError as e:
        if conn: conn.rollback()
        return api_error_response(e)
    except ValueError as e:
        if conn: conn.rollback()
        return jsonify({'error': str(e), 'code': 409}), 409
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route('/api/purchase-orders/<poid>/receive', methods=['PATCH'])
@limiter.limit("10 per minute")
def receive_purchase_order(poid):
    """Legacy endpoint: receive every remaining line into one GRN (kept for old UI)."""
    err = admin_required()
    if err: return err
    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, code, status, warehouse_id FROM purchase_order WHERE code=%s FOR UPDATE", (poid,))
        po = cursor.fetchone()
        if not po:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy đơn mua hàng', 'code': 404}), 404
        if po['status'] == 'Received':
            conn.commit()
            return jsonify({'message': 'Đơn mua hàng đã được nhập kho trước đó', 'POID': poid})
        # Whitelist: chỉ nhận đơn đã đặt / đang nhận dở
        if po['status'] not in ('Ordered', 'Partially_Received'):
            conn.rollback()
            return jsonify({'error': f'Không thể nhận đơn mua ở trạng thái {po["status"]}', 'code': 409}), 409
        old_status = po['status']
        product_ids = lock_po_products(cursor, po['id'])
        try:
            grn_code, new_status, warehouse_code, results = post_goods_receipt(
                cursor, po, None, None, 'Legacy receive endpoint', user_id_by_username(cursor, current_identity()))
        except ApiError as e:
            if e.status == 409 and 'đã nhận đủ' in e.message:   # không còn gì để nhận
                cursor.execute("UPDATE purchase_order SET status='Received' WHERE id=%s", (po['id'],))
                conn.commit()
                return jsonify({'message': 'Đơn mua hàng đã được nhập kho trước đó', 'POID': poid})
            raise
        supply.recompute(cursor, product_ids, f'Nhận hàng {grn_code} của PO {poid}',
                         user_id_by_username(cursor, current_identity()))
        audit(cursor, 'GRN_POSTED', entity_type='po', entity_id=poid, from_status=old_status,
              to_status=new_status, detail=f'GRN={grn_code} Warehouse={warehouse_code} (legacy receive)')
        conn.commit()
        first = results[0]
        return jsonify({
            'message': 'Nhập kho thành công',
            'POID': poid,
            'GRNID': grn_code,
            'InventoryID': first['InventoryID'],
            'OldQuantity': first['OldQuantity'],
            'NewQuantity': first['NewQuantity'],
            'AdjustmentID': first['AdjustmentID'],
        })
    except ApiError as e:
        if conn: conn.rollback()
        return api_error_response(e)
    except ValueError as e:
        if conn: conn.rollback()
        return jsonify({'error': str(e), 'code': 409}), 409
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def cancel_purchase_order(cursor, po, poid):
    """Hủy PO đã khóa và chưa nhận gì: tính lại lời hứa, mở lại PR nguồn, đóng hồ sơ duyệt đang chờ."""
    product_ids = lock_po_products(cursor, po['id'])
    cursor.execute("UPDATE purchase_order SET status='Cancelled' WHERE id=%s", (po['id'],))
    supply.recompute(cursor, product_ids, f'PO {poid} bị hủy', user_id_by_username(cursor, current_identity()))
    if po.get('pr_id'):        # K18: PR mở lại để lập PO thay thế
        cursor.execute("SELECT 1 FROM purchase_order WHERE pr_id=%s AND status<>'Cancelled' LIMIT 1", (po['pr_id'],))
        if not cursor.fetchone():
            cursor.execute("UPDATE purchase_requisition SET status='Approved' WHERE id=%s AND status='Converted'",
                           (po['pr_id'],))
    approvals.cancel(cursor, 'PO', po['id'])


@app.route('/api/purchase-orders/<poid>/status', methods=['PATCH'])
@limiter.limit("20 per minute")
def update_purchase_order_status(poid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    extra_fields = set(d.keys()) - {'Status'}
    if extra_fields:
        return jsonify({'error': f'Phát hiện trường không được phép (Mass Assignment): {", ".join(sorted(extra_fields))}', 'code': 400}), 400
    new_status = d.get('Status')
    if new_status not in ('Sent', 'Completed', 'Cancelled'):
        return jsonify({'error': 'Trạng thái không hợp lệ (Sent/Completed/Cancelled)', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT po.id, po.status, po.sent_at, po.pr_id, {PO_STATUS_SQL} AS ApiStatus
            FROM purchase_order po WHERE po.code=%s FOR UPDATE
        """, (poid,))
        po = cursor.fetchone()
        if not po:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy đơn mua hàng', 'code': 404}), 404
        if po['ApiStatus'] == new_status:
            conn.commit()
            return jsonify({'message': f'Đơn mua đã ở trạng thái {new_status}'})

        if new_status == 'Sent':
            if po['status'] != 'Ordered':
                conn.rollback()
                return jsonify({'error': 'Chỉ có thể gửi đơn đang ở trạng thái Ordered', 'code': 409}), 409
            approvals.require_approved(cursor, 'PO', po['id'])
            product_ids = lock_po_products(cursor, po['id'])
            cursor.execute("UPDATE purchase_order SET sent_at=NOW() WHERE id=%s", (po['id'],))
            supply.recompute(cursor, product_ids, f'PO {poid} đã gửi nhà cung cấp',
                             user_id_by_username(cursor, current_identity()))
        elif new_status == 'Completed':
            # v2 gộp 'Completed' vào 'Received' (đã nhận đủ là hoàn tất); chỉ kiểm điều kiện
            if po['status'] != 'Received':
                conn.rollback()
                return jsonify({'error': 'Chỉ có thể hoàn tất đơn đã nhận đủ hàng', 'code': 409}), 409
        else:
            cursor.execute("SELECT COALESCE(SUM(received_qty), 0) AS got FROM v_po_item_received WHERE po_id=%s", (po['id'],))
            if int(cursor.fetchone()['got'] or 0) > 0:
                conn.rollback()
                return jsonify({'error': 'Không thể hủy đơn đã phát sinh nhập kho', 'code': 409}), 409
            if po['status'] not in ('Draft', 'Ordered'):
                conn.rollback()
                return jsonify({'error': f'Không thể hủy đơn ở trạng thái {po["ApiStatus"]}', 'code': 409}), 409
            cancel_purchase_order(cursor, po, poid)
        audit(cursor, 'PO_STATUS_CHANGED', entity_type='po', entity_id=poid,
              from_status=po['ApiStatus'], to_status=new_status)
        conn.commit()
        return jsonify({'message': 'Đã cập nhật đơn mua hàng', 'POID': poid, 'Status': new_status})
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# ══════════════════════════════════════════════════════
#  GIAI ĐOẠN 2: ngày dự kiến PO, đóng thiếu, ATP, lời hứa, PR thiếu hụt
# ══════════════════════════════════════════════════════

def run_transaction(work):
    """Chạy work(cursor) trong một giao dịch READ COMMITTED; ApiError => rollback và trả lỗi."""
    conn = get_connection()
    cursor = None
    try:
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        response = work(cursor)
        conn.commit()
        return response
    except ApiError as e:
        conn.rollback()
        return api_error_response(e)
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        conn.close()


def required_reason(body):
    reason = str(body.get('Reason') or '').strip()[:255]
    if not reason:
        raise ApiError('Cần nhập Reason (lý do)', 400)
    return reason


def locked_po(cursor, poid):
    cursor.execute("""
        SELECT po.id, po.status, po.order_date,
               (SELECT COUNT(*) FROM purchase_order_closure c WHERE c.po_id = po.id) AS closed
        FROM purchase_order po WHERE po.code=%s FOR UPDATE
    """, (poid,))
    po = cursor.fetchone()
    if not po:
        raise ApiError('Không tìm thấy đơn mua hàng', 404)
    return po


def apply_po_expected_date(cursor, po, poid, new_date, reason, line_no, user_id):
    """Đổi ngày các dòng còn chờ của PO đã khóa: ghi lịch sử rồi tính lại lời hứa.
    Trả (các dòng đã đổi, lời hứa bị ảnh hưởng)."""
    if po['status'] not in ('Draft', 'Ordered', 'Partially_Received') or int(po['closed'] or 0):
        raise ApiError(f'Không thể đổi ngày của đơn ở trạng thái {po["status"]}', 409)
    if new_date and new_date < po['order_date'].isoformat():
        raise ApiError('ExpectedDate không được trước OrderDate', 400)
    product_ids = lock_po_products(cursor, po['id'])
    cursor.execute(supply.PO_LINE_SQL + " WHERE i.po_id=%s", (po['id'],))
    lines = [l for l in cursor.fetchall() if int(l['quantity']) > int(l['received'])
             and (line_no is None or l['line_no'] == line_no)]
    if not lines:
        raise ApiError('Không có dòng PO nào còn chờ nhận khớp yêu cầu', 409)
    changed = []
    for line in lines:
        old = supply.effective_date(line)
        if (old.isoformat() if old else None) == new_date:
            continue
        cursor.execute("""
            INSERT INTO po_expected_date_history (po_item_id, old_date, new_date, reason, changed_by_user_id)
            VALUES (%s, %s, %s, %s, %s)
        """, (line['po_item_id'], old, new_date, reason, user_id))
        cursor.execute("UPDATE purchase_order_item SET expected_date=%s WHERE id=%s",
                       (new_date, line['po_item_id']))
        changed.append(line['line_no'])
    affected = []
    if changed:
        affected = supply.recompute(cursor, product_ids, f'PO {poid} đổi ngày dự kiến: {reason}', user_id)
        audit(cursor, 'PO_DATE_CHANGED', entity_type='po', entity_id=poid,
              detail=f'Lines={changed} NewDate={new_date} Reason={reason}'[:255])
    return changed, affected


@app.route('/api/purchase-orders/<poid>/expected-date', methods=['PATCH'])
@limiter.limit("20 per minute")
def update_po_expected_date(poid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'ExpectedDate', 'Reason', 'LineNo'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    if 'ExpectedDate' not in clean:
        return jsonify({'error': 'Thiếu ExpectedDate (gửi null nếu nhà cung cấp chưa xác nhận ngày)', 'code': 400}), 400

    def work(cursor):
        reason = required_reason(clean)
        try:
            new_date = optional_date(clean['ExpectedDate'], 'ExpectedDate', date.today().isoformat())
            line_no = parse_int(clean['LineNo']) if clean.get('LineNo') not in (None, '') else None
        except ValueError as e:
            raise ApiError(str(e), 400)
        po = locked_po(cursor, poid)
        changed, affected = apply_po_expected_date(cursor, po, poid, new_date, reason, line_no,
                                                   user_id_by_username(cursor, current_identity()))
        return jsonify({'message': 'Đã cập nhật ngày dự kiến' if changed else 'Ngày dự kiến không đổi',
                        'POID': poid, 'ExpectedDate': new_date, 'ChangedLines': changed,
                        'AffectedPromises': affected})

    return run_transaction(work)


@app.route('/api/purchase-orders/<poid>/expected-date-history', methods=['GET'])
@limiter.limit("30 per minute")
def get_po_expected_date_history(poid):
    err = admin_required()
    if err: return err

    def work(cursor):
        if not id_of(cursor, 'purchase_order', poid):
            raise ApiError('Không tìm thấy đơn mua hàng', 404)
        cursor.execute("""
            SELECT i.line_no AS LineNo, p.sku AS ProductID, h.old_date AS OldDate, h.new_date AS NewDate,
                   h.reason AS Reason, u.username AS ChangedBy, h.changed_at AS ChangedAt
            FROM po_expected_date_history h
            JOIN purchase_order_item i ON i.id = h.po_item_id
            JOIN purchase_order po ON po.id = i.po_id
            JOIN product p ON p.id = i.product_id
            LEFT JOIN app_user u ON u.id = h.changed_by_user_id
            WHERE po.code=%s ORDER BY h.changed_at, h.id
        """, (poid,))
        return jsonify(json_safe(cursor.fetchall()))

    return run_transaction(work)


@app.route('/api/purchase-orders/<poid>/close-short', methods=['POST'])
@limiter.limit("10 per minute")
def close_purchase_order_short(poid):
    """K19: đóng PO đã nhận một phần; phần còn lại không còn là nguồn cung."""
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'Reason'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    def work(cursor):
        reason = required_reason(clean)
        po = locked_po(cursor, poid)
        if int(po['closed']):
            return jsonify({'message': 'Đơn mua đã được đóng thiếu trước đó', 'POID': poid})
        if po['status'] != 'Partially_Received':
            raise ApiError('Chỉ đóng thiếu đơn đã nhận một phần (chưa nhận gì thì hãy hủy đơn)', 409)
        product_ids = lock_po_products(cursor, po['id'])
        user_id = user_id_by_username(cursor, current_identity())
        cursor.execute("INSERT INTO purchase_order_closure (po_id, reason, closed_by_user_id) VALUES (%s, %s, %s)",
                       (po['id'], reason, user_id))
        cursor.execute("UPDATE purchase_order SET status='Received' WHERE id=%s", (po['id'],))
        affected = supply.recompute(cursor, product_ids, f'PO {poid} đóng thiếu: {reason}', user_id)
        audit(cursor, 'PO_CLOSED_SHORT', entity_type='po', entity_id=poid,
              from_status='Partially_Received', to_status='Received', detail=reason)
        return jsonify({'message': 'Đã đóng đơn mua thiếu', 'POID': poid, 'Status': 'Received',
                        'ClosedShort': True, 'AffectedPromises': affected})

    return run_transaction(work)


def later_of(dates):
    """Ngày của cả đơn = dòng muộn nhất; chỉ cần một dòng chưa biết thì cả đơn chưa biết."""
    dates = list(dates)
    return None if not dates or None in dates else max(dates)


@app.route('/api/atp', methods=['GET'])
@limiter.limit("60 per minute")
def get_product_atp():
    err = admin_required()
    if err: return err

    def work(cursor):
        sku = str(request.args.get('product_id') or '').strip()
        try:
            quantity = parse_int(request.args.get('quantity') or 1)
            requested = optional_date(request.args.get('requested_date'), 'requested_date')
        except ValueError as e:
            raise ApiError(str(e), 400)
        if quantity < 1:
            raise ApiError('quantity phải lớn hơn 0', 400)
        cursor.execute("SELECT id FROM product WHERE sku=%s AND deleted_at IS NULL", (sku,))
        product = cursor.fetchone()
        if not product:
            raise ApiError('Sản phẩm không tồn tại', 404)
        result = supply.atp(cursor, product['id'], quantity, date.today())
        result.update({'ProductID': sku, 'AsOf': date.today().isoformat(), 'RequestedDate': requested,
                       'MeetsRequestedDate': None if not requested else
                       bool(result['EarliestDate'] and result['EarliestDate'] <= requested)})
        return jsonify(result)

    return run_transaction(work)


def find_order(cursor, oid, customer_code=None, lock=False):
    sql = """SELECT o.id, o.status, o.requested_date, cu.code AS CustomerCode
             FROM sales_order o JOIN customer cu ON cu.id = o.customer_id WHERE o.code=%s"""
    params = [oid]
    if customer_code is not None:
        sql += " AND cu.code=%s"
        params.append(customer_code)
    cursor.execute(sql + (" FOR UPDATE" if lock else ""), tuple(params))
    order = cursor.fetchone()
    if not order:
        raise ApiError('Không tìm thấy đơn hàng', 404)
    return order


def pending_order_lines(cursor, oid):
    """Khóa đơn Pending rồi khóa sản phẩm của nó. Trả về (đơn, dòng)."""
    order = find_order(cursor, oid, lock=True)
    if order['status'] != 'Pending':
        raise ApiError(f'Chỉ áp dụng cho đơn Pending (hiện tại: {order["status"]})', 409)
    lines = supply.order_lines(cursor, order['id'])
    supply.lock_products(cursor, [l['product_id'] for l in lines])
    return order, lines


@app.route('/api/orders/<oid>/atp', methods=['GET'])
@limiter.limit("60 per minute")
def get_order_atp(oid):
    err = admin_required()
    if err: return err

    def work(cursor):
        order = find_order(cursor, oid)
        if order['status'] != 'Pending':
            raise ApiError(f'ATP chỉ tính cho đơn Pending (hiện tại: {order["status"]})', 409)
        requested = order['requested_date'].isoformat() if order['requested_date'] else None
        lines = []
        for line in supply.order_lines(cursor, order['id']):
            result = supply.atp(cursor, line['product_id'], line['quantity'], date.today(), line['id'])
            result.update({'LineID': line['id'], 'LineNo': line['line_no'], 'ProductID': line['sku']})
            lines.append(result)
        earliest = later_of(l['EarliestDate'] for l in lines)
        return jsonify({'OrderID': oid, 'AsOf': date.today().isoformat(), 'RequestedDate': requested,
                        'EarliestDate': earliest, 'Shortage': sum(l['Shortage'] for l in lines),
                        'MeetsRequestedDate': None if not requested else bool(earliest and earliest <= requested),
                        'Lines': lines})

    return run_transaction(work)


# ══════════════════════════════════════════════════════
#  PHASE 3.1: CỔNG NHÀ CUNG CẤP
#  Mọi truy vấn lọc theo supplier_id lấy từ phiên đăng nhập, không lấy từ tham số của client.
# ══════════════════════════════════════════════════════

# Nhà cung cấp chỉ thấy đơn đã gửi cho họ (hoặc đã có hàng nhận); đơn chưa gửi là nội bộ
SUPPLIER_VISIBLE = "(po.sent_at IS NOT NULL OR po.status IN ('Partially_Received','Received'))"


def supplier_pk_of_session(cursor):
    supplier_pk = id_of(cursor, 'supplier', get_jwt().get('supplier_id'))
    if not supplier_pk:
        raise ApiError('Forbidden: Không xác định được nhà cung cấp', 403)
    return supplier_pk


def supplier_po(cursor, poid, lock=False):
    """Đơn mua của đúng nhà cung cấp đang đăng nhập; đơn của người khác trả 404 như không tồn tại."""
    supplier_pk = supplier_pk_of_session(cursor)
    cursor.execute(f"""
        SELECT po.id, po.code, po.status, po.order_date, po.shipping_fee, {PO_STATUS_SQL} AS ApiStatus,
               w.name AS warehouse_name, w.address AS warehouse_address,
               (SELECT COUNT(*) FROM purchase_order_closure c WHERE c.po_id = po.id) AS closed
        FROM purchase_order po LEFT JOIN warehouse w ON w.id = po.warehouse_id
        WHERE po.code=%s AND po.supplier_id=%s AND {SUPPLIER_VISIBLE}{' FOR UPDATE' if lock else ''}
    """, (poid, supplier_pk))
    po = cursor.fetchone()
    if not po:
        raise ApiError('Không tìm thấy đơn mua hàng', 404)
    return po


def po_open_for_supplier(po):
    return po['status'] in ('Ordered', 'Partially_Received') and not int(po['closed'] or 0)


def po_responses(cursor, po_pks):
    """{po_id: [phản hồi theo thời gian]}, kèm quyết định và cờ 'đã bị đề xuất mới thay'."""
    if not po_pks:
        return {}
    marks = ','.join(['%s'] * len(po_pks))
    cursor.execute(f"""
        SELECT r.id, r.po_id, r.kind, r.line_no, r.proposed_date, r.note, r.created_at, u.username,
               d.decision, d.reason AS decision_reason, d.decided_at
        FROM po_supplier_response r
        LEFT JOIN po_date_proposal_decision d ON d.response_id = r.id
        LEFT JOIN app_user u ON u.id = r.supplier_user_id
        WHERE r.po_id IN ({marks}) ORDER BY r.created_at, r.id
    """, tuple(po_pks))
    grouped = {}
    for r in cursor.fetchall():
        rows = grouped.setdefault(r['po_id'], [])
        if r['kind'] == 'PROPOSE_DATE':     # đề xuất mới thay đề xuất cũ cùng phạm vi dòng
            for old in rows:
                if old['kind'] == 'PROPOSE_DATE' and (
                        r['line_no'] is None or old['line_no'] is None or old['line_no'] == r['line_no']):
                    old['superseded'] = True
        rows.append(dict(r, superseded=False))
    return grouped


def confirmation_of(responses):
    answers = [r['kind'] for r in responses if r['kind'] in ('CONFIRM', 'REJECT')]
    return {'CONFIRM': 'Confirmed', 'REJECT': 'Rejected'}[answers[-1]] if answers else 'Unconfirmed'


def is_pending_proposal(r):
    return r['kind'] == 'PROPOSE_DATE' and not r['decision'] and not r['superseded']


def response_view(r):
    return {'ResponseID': r['id'], 'Kind': r['kind'], 'LineNo': r['line_no'], 'ProposedDate': r['proposed_date'],
            'Note': r['note'], 'CreatedAt': r['created_at'], 'By': r['username'], 'Decision': r['decision'],
            'DecisionReason': r['decision_reason'], 'DecidedAt': r['decided_at'],
            'Superseded': r['superseded'], 'Pending': is_pending_proposal(r)}


def supplier_po_view(cursor, po, responses):
    today = date.today()
    cursor.execute(supply.PO_LINE_SQL + " WHERE i.po_id=%s", (po['id'],))
    due = {l['line_no']: supply.po_line_state(l, today)[1] for l in cursor.fetchall()}
    cursor.execute("""
        SELECT i.line_no AS LineNo, p.sku AS ProductID, p.name AS ProductName, u.code AS Unit,
               i.quantity AS Quantity, i.unit_price AS UnitPrice, i.vat_rate AS VatRate,
               i.line_net AS LineTotal, i.vat_amount AS VatAmount, r.received_qty AS ReceivedQuantity
        FROM purchase_order_item i
        JOIN v_po_item_received r ON r.po_item_id = i.id
        JOIN product p ON p.id = i.product_id
        JOIN unit_of_measure u ON u.id = p.uom_id
        WHERE i.po_id=%s ORDER BY i.line_no
    """, (po['id'],))
    items = cursor.fetchall()
    open_dates, all_dates = [], []
    for item in items:
        item['ExpectedDate'] = due.get(item['LineNo'])
        item['ReceivedQuantity'] = int(item['ReceivedQuantity'] or 0)
        all_dates.append(item['ExpectedDate'])
        if item['Quantity'] > item['ReceivedQuantity']:
            open_dates.append(item['ExpectedDate'])
    dates = open_dates or all_dates
    return {
        'POID': po['code'], 'OrderDate': po['order_date'], 'Status': po['ApiStatus'],
        'ClosedShort': bool(int(po['closed'] or 0)), 'CanRespond': po_open_for_supplier(po),
        'ExpectedDate': None if not dates or None in dates else max(dates),
        'WarehouseName': po['warehouse_name'], 'WarehouseAddress': po['warehouse_address'],
        'ShippingFee': po['shipping_fee'],
        'TotalAmount': sum(i['LineTotal'] for i in items), 'TaxAmount': sum(i['VatAmount'] for i in items),
        'Confirmation': confirmation_of(responses), 'Items': items,
        'Responses': [response_view(r) for r in responses],
    }


@app.route('/api/supplier/me', methods=['GET'])
@limiter.limit("60 per minute")
def supplier_me():
    def work(cursor):
        cursor.execute("SELECT code AS SupplierID, name AS SupplierName, tax_code AS TaxCode, phone AS Phone, "
                       "email AS Email, address AS Address FROM supplier WHERE id=%s",
                       (supplier_pk_of_session(cursor),))
        return jsonify(json_safe(cursor.fetchone()))
    return run_transaction(work)


@app.route('/api/supplier/purchase-orders', methods=['GET'])
@limiter.limit("30 per minute")
def supplier_list_purchase_orders():
    def work(cursor):
        cursor.execute(f"""
            SELECT po.code FROM purchase_order po WHERE po.supplier_id=%s AND {SUPPLIER_VISIBLE}
            ORDER BY po.order_date DESC, po.id DESC
        """, (supplier_pk_of_session(cursor),))
        orders = [supplier_po(cursor, r['code']) for r in cursor.fetchall()]
        responses = po_responses(cursor, [po['id'] for po in orders])
        return jsonify(json_safe([supplier_po_view(cursor, po, responses.get(po['id'], [])) for po in orders]))
    return run_transaction(work)


@app.route('/api/supplier/purchase-orders/<poid>', methods=['GET'])
@limiter.limit("60 per minute")
def supplier_get_purchase_order(poid):
    def work(cursor):
        po = supplier_po(cursor, poid)
        return jsonify(json_safe(supplier_po_view(cursor, po, po_responses(cursor, [po['id']]).get(po['id'], []))))
    return run_transaction(work)


def add_supplier_response(cursor, po, kind, note, line_no=None, proposed_date=None):
    cursor.execute("""
        INSERT INTO po_supplier_response (po_id, kind, line_no, proposed_date, note, supplier_user_id)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (po['id'], kind, line_no, proposed_date, note, user_id_by_username(cursor, current_identity())))
    response_id = cursor.lastrowid
    audit(cursor, f'PO_SUPPLIER_{kind}', entity_type='po', entity_id=po['code'][:40],
          detail=f'NewDate={proposed_date} Note={note or "-"}'[:255])
    return response_id


@app.route('/api/supplier/purchase-orders/<poid>/respond', methods=['POST'])
@limiter.limit("20 per minute")
def supplier_respond_purchase_order(poid):
    clean, err_msg = extract_whitelisted_fields(request.get_json(silent=True) or {}, {'Action', 'Note'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    action = clean.get('Action')
    if action not in ('Confirm', 'Reject'):
        return jsonify({'error': 'Action phải là Confirm hoặc Reject', 'code': 400}), 400
    note = str(clean.get('Note') or '').strip()[:255] or None
    if action == 'Reject' and not note:
        return jsonify({'error': 'Cần nhập lý do từ chối', 'code': 400}), 400

    def work(cursor):
        po = supplier_po(cursor, poid, lock=True)
        if not po_open_for_supplier(po):
            raise ApiError('Đơn mua này không còn nhận phản hồi', 409)
        current = confirmation_of(po_responses(cursor, [po['id']]).get(po['id'], []))
        if current == 'Confirmed':
            raise ApiError('Đơn đã được xác nhận; liên hệ bên mua nếu cần thay đổi', 409)
        if action == 'Reject' and (current == 'Rejected' or po['status'] != 'Ordered'):
            raise ApiError('Không thể từ chối đơn ở trạng thái này', 409)
        add_supplier_response(cursor, po, action.upper(), note)
        return jsonify({'message': 'Đã gửi phản hồi', 'POID': poid,
                        'Confirmation': 'Confirmed' if action == 'Confirm' else 'Rejected'}), 201
    return run_transaction(work)


@app.route('/api/supplier/purchase-orders/<poid>/propose-date', methods=['POST'])
@limiter.limit("20 per minute")
def supplier_propose_date(poid):
    """Chỉ ghi ĐỀ XUẤT: ngày trên đơn, ATP và lời hứa giữ nguyên tới khi quản trị viên duyệt."""
    clean, err_msg = extract_whitelisted_fields(request.get_json(silent=True) or {},
                                                {'ProposedDate', 'Reason', 'LineNo'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    def work(cursor):
        reason = required_reason(clean)
        po = supplier_po(cursor, poid, lock=True)
        try:
            new_date = optional_date(clean.get('ProposedDate'), 'ProposedDate', date.today().isoformat())
            line_no = parse_int(clean['LineNo']) if clean.get('LineNo') not in (None, '') else None
        except ValueError as e:
            raise ApiError(str(e), 400)
        if not new_date or new_date < po['order_date'].isoformat():
            raise ApiError('Cần ProposedDate không trước ngày đặt hàng', 400)
        if not po_open_for_supplier(po):
            raise ApiError('Đơn mua này không còn nhận đề xuất', 409)
        cursor.execute(supply.PO_LINE_SQL + " WHERE i.po_id=%s", (po['id'],))
        if not any(int(l['quantity']) > int(l['received']) and (line_no is None or l['line_no'] == line_no)
                   for l in cursor.fetchall()):
            raise ApiError('Không có dòng nào còn chờ giao khớp yêu cầu', 409)
        for r in po_responses(cursor, [po['id']]).get(po['id'], []):
            if is_pending_proposal(r) and r['line_no'] == line_no and r['proposed_date'].isoformat() == new_date:
                raise ApiError('Đề xuất này đang chờ duyệt', 409)
        response_id = add_supplier_response(cursor, po, 'PROPOSE_DATE', reason, line_no, new_date)
        return jsonify({'message': 'Đã gửi đề xuất, chờ bên mua duyệt', 'POID': poid,
                        'ResponseID': response_id}), 201
    return run_transaction(work)


@app.route('/api/purchase-orders/<poid>/supplier-responses', methods=['GET'])
@limiter.limit("30 per minute")
def get_po_supplier_responses(poid):
    err = admin_required()
    if err: return err

    def work(cursor):
        po_pk = id_of(cursor, 'purchase_order', poid)
        if not po_pk:
            raise ApiError('Không tìm thấy đơn mua hàng', 404)
        return jsonify(json_safe([response_view(r) for r in po_responses(cursor, [po_pk]).get(po_pk, [])]))
    return run_transaction(work)


@app.route('/api/purchase-orders/<poid>/date-proposals/<int:response_id>/decision', methods=['POST'])
@limiter.limit("20 per minute")
def decide_po_date_proposal(poid, response_id):
    err = admin_required()
    if err: return err
    clean, err_msg = extract_whitelisted_fields(request.get_json(silent=True) or {}, {'Decision', 'Reason'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    decision = clean.get('Decision')
    if decision not in ('Approve', 'Reject'):
        return jsonify({'error': 'Decision phải là Approve hoặc Reject', 'code': 400}), 400
    note = str(clean.get('Reason') or '').strip()[:255] or None
    if decision == 'Reject' and not note:
        return jsonify({'error': 'Cần nhập lý do từ chối (nhà cung cấp sẽ thấy)', 'code': 400}), 400

    def work(cursor):
        po = locked_po(cursor, poid)
        found = [r for r in po_responses(cursor, [po['id']]).get(po['id'], [])
                 if r['id'] == response_id and r['kind'] == 'PROPOSE_DATE']
        if not found:
            raise ApiError('Không tìm thấy đề xuất của đơn mua này', 404)
        proposal = found[0]
        if not is_pending_proposal(proposal):
            raise ApiError('Đề xuất đã được quyết định hoặc đã bị đề xuất mới thay', 409)
        user_id = user_id_by_username(cursor, current_identity())
        changed, affected = [], []
        if decision == 'Approve':
            new_date = proposal['proposed_date'].isoformat()
            if new_date < date.today().isoformat():
                raise ApiError('Ngày đề xuất đã qua; yêu cầu nhà cung cấp đề xuất lại', 409)
            changed, affected = apply_po_expected_date(
                cursor, po, poid, new_date, f'NCC đề xuất: {proposal["note"]}'[:255], proposal['line_no'], user_id)
        cursor.execute("""
            INSERT INTO po_date_proposal_decision (response_id, decision, reason, decided_by_user_id)
            VALUES (%s, %s, %s, %s)
        """, (response_id, 'Approved' if decision == 'Approve' else 'Rejected', note, user_id))
        audit(cursor, 'PO_DATE_PROPOSAL_DECIDED', entity_type='po', entity_id=poid,
              to_status=decision, detail=f'Response={response_id}')
        return jsonify({'message': 'Đã duyệt đề xuất' if decision == 'Approve' else 'Đã từ chối đề xuất',
                        'POID': poid, 'ChangedLines': changed, 'AffectedPromises': affected})
    return run_transaction(work)


# ══════════════════════════════════════════════════════
#  Phase 3.2: yêu cầu báo giá (RFQ)
# ══════════════════════════════════════════════════════

def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def utc_iso(value):
    return value.strftime('%Y-%m-%dT%H:%M:%SZ') if value else None


def parse_deadline(value):
    """ISO 8601 có múi giờ -> UTC không múi giờ; phải ở tương lai."""
    try:
        moment = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
    except ValueError:
        raise ApiError('Deadline phải là thời điểm ISO 8601, ví dụ 2027-01-15T17:00:00Z', 400)
    if moment.tzinfo is None:
        raise ApiError('Deadline cần có múi giờ (Z hoặc +07:00)', 400)
    moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    if moment <= utc_now():
        raise ApiError('Deadline phải ở tương lai', 400)
    return moment


def rfq_status(rfq):
    """Không có job nền: đã phát hành mà qua hạn thì coi là đã đóng."""
    if rfq['status'] == 'Published' and rfq['deadline'] <= utc_now():
        return 'Closed'
    return rfq['status']


RFQ_SELECT = """
    SELECT r.id, r.code, r.title, r.deadline, r.status, r.note, r.close_reason, r.published_at, r.created_at,
           r.pr_id, r.warehouse_id, r.created_by_user_id, pr.code AS pr_code, w.code AS warehouse_code,
           u.username AS created_by
    FROM rfq r
    LEFT JOIN purchase_requisition pr ON pr.id = r.pr_id
    LEFT JOIN warehouse w ON w.id = r.warehouse_id
    LEFT JOIN app_user u ON u.id = r.created_by_user_id
"""


def find_rfq(cursor, code, lock=False):
    if lock:        # khóa riêng dòng RFQ để không khóa lây bảng nối
        cursor.execute("SELECT id FROM rfq WHERE code=%s FOR UPDATE", (code,))
        cursor.fetchone()
    cursor.execute(RFQ_SELECT + " WHERE r.code=%s", (code,))
    rfq = cursor.fetchone()
    if not rfq:
        raise ApiError('Không tìm thấy yêu cầu báo giá', 404)
    return rfq


def rfq_items(cursor, rfq_pk):
    cursor.execute("""
        SELECT i.id, i.line_no, i.product_id, i.quantity, i.needed_date, p.sku, p.name, u.code AS unit, t.rate
        FROM rfq_item i
        JOIN product p ON p.id = i.product_id
        JOIN unit_of_measure u ON u.id = p.uom_id
        JOIN tax_rate t ON t.id = p.tax_rate_id
        WHERE i.rfq_id=%s ORDER BY i.line_no
    """, (rfq_pk,))
    return cursor.fetchall()


def rfq_item_view(item):
    return {'LineNo': item['line_no'], 'ProductID': item['sku'], 'ProductName': item['name'], 'Unit': item['unit'],
            'Quantity': item['quantity'], 'NeededDate': item['needed_date']}


def rfq_quotes(cursor, rfq_pk, supplier_pk=None):
    """Mọi phiên bản báo giá (của một nhà cung cấp nếu nêu), cũ trước; kèm các dòng."""
    cursor.execute(f"""
        SELECT q.id, q.supplier_id, q.version, q.delivery_date, q.lead_time_days, q.note, q.submitted_at,
               s.code AS supplier_code, s.name AS supplier_name, s.status AS supplier_status, s.deleted_at
        FROM quote q JOIN supplier s ON s.id = q.supplier_id
        WHERE q.rfq_id=%s{' AND q.supplier_id=%s' if supplier_pk else ''} ORDER BY q.supplier_id, q.version
    """, (rfq_pk, supplier_pk) if supplier_pk else (rfq_pk,))
    quotes = cursor.fetchall()
    cursor.execute("""
        SELECT qi.quote_id, i.line_no, i.quantity, qi.unit_price, qi.vat_rate, qi.min_quantity
        FROM quote_item qi
        JOIN quote q ON q.id = qi.quote_id
        JOIN rfq_item i ON i.id = qi.rfq_item_id
        WHERE q.rfq_id=%s ORDER BY i.line_no
    """, (rfq_pk,))
    lines = {}
    for row in cursor.fetchall():
        lines.setdefault(row['quote_id'], []).append(row)
    for quote in quotes:
        quote['lines'] = lines.get(quote['id'], [])
    return quotes


def latest_quotes(quotes):
    return list({q['supplier_id']: q for q in quotes}.values())


def quote_view(quote):
    items, total, tax = [], Decimal(0), Decimal(0)
    for line in quote['lines']:
        net = line['unit_price'] * line['quantity']
        vat = (net * line['vat_rate'] / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        total, tax = total + net, tax + vat
        items.append({'LineNo': line['line_no'], 'UnitPrice': line['unit_price'], 'VatRate': line['vat_rate'],
                      'MinQuantity': line['min_quantity'], 'LineTotal': net})
    return {'QuoteID': quote['id'], 'Version': quote['version'], 'DeliveryDate': quote['delivery_date'],
            'LeadTimeDays': quote['lead_time_days'], 'Note': quote['note'],
            'SubmittedAt': utc_iso(quote['submitted_at']), 'Items': items,
            'TotalAmount': total, 'TaxAmount': tax, 'GrandTotal': total + tax}


def quote_issues(quote):
    """Lý do một báo giá không được chọn; rỗng là chọn được."""
    issues = []
    if quote['supplier_status'] != 'Active' or quote['deleted_at']:
        issues.append('Nhà cung cấp đã ngừng hoạt động')
    if quote['delivery_date'] < date.today():
        issues.append('Ngày giao đã qua')
    for line in quote['lines']:
        if line['min_quantity'] > line['quantity']:
            issues.append(f"Dòng {line['line_no']}: số tối thiểu {line['min_quantity']} "
                          f"lớn hơn số cần {line['quantity']}")
    return issues


def rfq_award_of(cursor, rfq_pk):
    cursor.execute("""
        SELECT a.quote_id, a.reason, a.awarded_at, u.username, po.code AS po_code, po.sent_at,
               po.status AS po_status, s.id AS supplier_pk, s.code AS supplier_code, s.name AS supplier_name
        FROM rfq_award a
        JOIN purchase_order po ON po.id = a.po_id
        JOIN quote q ON q.id = a.quote_id
        JOIN supplier s ON s.id = q.supplier_id
        LEFT JOIN app_user u ON u.id = a.awarded_by_user_id
        WHERE a.rfq_id=%s
    """, (rfq_pk,))
    return cursor.fetchone()


def rfq_admin_view(cursor, rfq):
    status = rfq_status(rfq)
    visible = status in ('Closed', 'Awarded') or (status == 'Cancelled' and rfq['deadline'] <= utc_now())
    cursor.execute("SELECT s.code AS SupplierID, s.name AS SupplierName FROM rfq_invite v "
                   "JOIN supplier s ON s.id = v.supplier_id WHERE v.rfq_id=%s ORDER BY s.code", (rfq['id'],))
    invites = cursor.fetchall()
    quotes = latest_quotes(rfq_quotes(cursor, rfq['id']))
    if visible:
        shown = [dict(quote_view(q), SupplierID=q['supplier_code'], SupplierName=q['supplier_name'],
                      Issues=quote_issues(q)) for q in quotes]
        shown.sort(key=lambda q: (q['GrandTotal'], q['DeliveryDate']))
    else:           # giấu giá tới hạn: chỉ cho biết ai đã nộp
        shown = [{'SupplierID': q['supplier_code'], 'SupplierName': q['supplier_name'], 'Version': q['version'],
                  'SubmittedAt': utc_iso(q['submitted_at'])} for q in quotes]
    award = rfq_award_of(cursor, rfq['id'])
    return {'RFQID': rfq['code'], 'Title': rfq['title'], 'Status': status, 'Deadline': utc_iso(rfq['deadline']),
            'PRID': rfq['pr_code'], 'WarehouseID': rfq['warehouse_code'], 'Note': rfq['note'],
            'CreatedBy': rfq['created_by'], 'CloseReason': rfq['close_reason'], 'PricesVisible': visible,
            'Items': [rfq_item_view(i) for i in rfq_items(cursor, rfq['id'])], 'Invites': invites, 'Quotes': shown,
            'Award': award and {'QuoteID': award['quote_id'], 'SupplierID': award['supplier_code'],
                                'SupplierName': award['supplier_name'], 'POID': award['po_code'],
                                'Reason': award['reason'], 'By': award['username'], 'At': award['awarded_at']}}


def usable_supplier_ids(cursor, codes):
    if not isinstance(codes, list) or len(codes) > 20:
        raise ApiError('Suppliers phải là danh sách tối đa 20 mã nhà cung cấp', 400)
    codes = [str(c).strip() for c in codes]
    if len(set(codes)) != len(codes):
        raise ApiError('Suppliers bị lặp', 400)
    ids = []
    for code in codes:
        cursor.execute("SELECT id FROM supplier WHERE code=%s AND status='Active' AND deleted_at IS NULL", (code,))
        row = cursor.fetchone()
        if not row:
            raise ApiError(f'Nhà cung cấp {code} không tồn tại hoặc đã ngừng hoạt động', 400)
        ids.append(row['id'])
    return ids


def rfq_body(allowed):
    clean, err_msg = extract_whitelisted_fields(request.get_json(silent=True) or {}, allowed)
    if err_msg:
        raise ApiError(err_msg, 400)
    return clean


def admin_transaction(work):
    err = admin_required()
    if err: return err
    return run_transaction(work)


@app.route('/api/rfqs', methods=['GET'])
@limiter.limit("30 per minute")
def get_rfqs():
    def work(cursor):
        cursor.execute("""
            SELECT r.code AS RFQID, r.title AS Title, r.status, r.deadline,
                   (SELECT COUNT(*) FROM rfq_item i WHERE i.rfq_id = r.id) AS ItemCount,
                   (SELECT COUNT(*) FROM rfq_invite v WHERE v.rfq_id = r.id) AS InvitedCount,
                   (SELECT COUNT(DISTINCT q.supplier_id) FROM quote q WHERE q.rfq_id = r.id) AS QuoteCount,
                   (SELECT po.code FROM rfq_award a JOIN purchase_order po ON po.id = a.po_id
                     WHERE a.rfq_id = r.id) AS POID
            FROM rfq r ORDER BY r.created_at DESC, r.id DESC
        """)
        rows = cursor.fetchall()
        for row in rows:
            row['Status'] = rfq_status(row)
            row['Deadline'] = utc_iso(row.pop('deadline'))
            del row['status']
        return jsonify(json_safe(rows))
    return admin_transaction(work)


@app.route('/api/rfqs', methods=['POST'])
@limiter.limit("10 per minute")
def add_rfq():
    def work(cursor):
        data = rfq_body({'Title', 'PRID', 'WarehouseID', 'Deadline', 'Note', 'Items', 'Suppliers'})
        title = str(data.get('Title') or '').strip()[:150]
        if not title:
            raise ApiError('Cần Title (tên yêu cầu báo giá)', 400)
        deadline = parse_deadline(data.get('Deadline'))
        warehouse_pk = None
        if data.get('WarehouseID'):
            warehouse_pk = id_of(cursor, 'warehouse', str(data['WarehouseID']).strip())
            if not warehouse_pk:
                raise ApiError('Kho không tồn tại', 400)
        pr_pk, lines = None, []       # (product_id, số lượng, ngày cần)
        prid = str(data.get('PRID') or '').strip()
        if prid:
            if data.get('Items'):
                raise ApiError('Lấy từ PR thì không nhập Items: dòng hàng theo PR', 400)
            cursor.execute("SELECT id, status, warehouse_id FROM purchase_requisition WHERE code=%s FOR UPDATE", (prid,))
            pr = cursor.fetchone()
            if not pr:
                raise ApiError('Không tìm thấy yêu cầu mua hàng', 404)
            if pr['status'] != 'Approved':
                raise ApiError('Chỉ lập RFQ từ yêu cầu mua đã duyệt', 409)
            cursor.execute("SELECT 1 FROM rfq WHERE pr_id=%s AND status IN ('Draft','Published','Closed') LIMIT 1",
                           (pr['id'],))
            if cursor.fetchone():
                raise ApiError('Yêu cầu mua này đã có RFQ đang chạy', 409)
            pr_pk = pr['id']
            warehouse_pk = warehouse_pk or pr['warehouse_id']
            cursor.execute("SELECT product_id, quantity FROM purchase_requisition_item WHERE pr_id=%s ORDER BY line_no",
                           (pr_pk,))
            lines = [(r['product_id'], r['quantity'], None) for r in cursor.fetchall()]
            if not lines:
                raise ApiError('Yêu cầu mua không có dòng hàng', 409)
        else:
            raw = data.get('Items')
            needed = {}
            for sku, quantity in parse_line_items(raw, what='yêu cầu báo giá'):
                cursor.execute("SELECT id FROM product WHERE sku=%s AND deleted_at IS NULL", (sku,))
                product = cursor.fetchone()
                if not product:
                    raise ApiError(f'Sản phẩm {sku} không tồn tại', 400)
                needed[sku] = None
                lines.append((product['id'], quantity, sku))
            try:
                for entry in raw:
                    sku = str(entry.get('ProductID') or '').strip()
                    needed[sku] = optional_date(entry.get('NeededDate'), 'NeededDate', date.today().isoformat())
            except ValueError as e:
                raise ApiError(str(e), 400)
            lines = [(product_id, quantity, needed[sku]) for product_id, quantity, sku in lines]
        supplier_ids = usable_supplier_ids(cursor, data.get('Suppliers') or [])
        code = next_code(cursor, 'RFQ', 'RFQ')
        cursor.execute("""
            INSERT INTO rfq (code, title, pr_id, warehouse_id, deadline, note, created_by_user_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (code, title, pr_pk, warehouse_pk, deadline, str(data.get('Note') or '').strip()[:255] or None,
              user_id_by_username(cursor, current_identity())))
        rfq_pk = cursor.lastrowid
        for line_no, (product_id, quantity, needed_date) in enumerate(lines, start=1):
            cursor.execute("INSERT INTO rfq_item (rfq_id, line_no, product_id, quantity, needed_date) "
                           "VALUES (%s, %s, %s, %s, %s)", (rfq_pk, line_no, product_id, quantity, needed_date))
        for supplier_pk in supplier_ids:
            cursor.execute("INSERT INTO rfq_invite (rfq_id, supplier_id) VALUES (%s, %s)", (rfq_pk, supplier_pk))
        audit(cursor, 'RFQ_CREATED', entity_type='rfq', entity_id=code)
        return jsonify({'message': 'Đã tạo yêu cầu báo giá (chưa phát hành)', 'RFQID': code}), 201
    return admin_transaction(work)


@app.route('/api/rfqs/<rfqid>', methods=['GET'])
@limiter.limit("60 per minute")
def get_rfq(rfqid):
    return admin_transaction(lambda cursor: jsonify(json_safe(rfq_admin_view(cursor, find_rfq(cursor, rfqid)))))


@app.route('/api/rfqs/<rfqid>/publish', methods=['POST'])
@limiter.limit("20 per minute")
def publish_rfq(rfqid):
    def work(cursor):
        rfq = find_rfq(cursor, rfqid, lock=True)
        if rfq['status'] != 'Draft':
            raise ApiError('Chỉ phát hành được RFQ nháp', 409)
        if rfq['deadline'] <= utc_now():
            raise ApiError('Hạn nộp đã qua; hủy và tạo RFQ mới', 409)
        cursor.execute("SELECT s.status, s.deleted_at FROM rfq_invite v JOIN supplier s ON s.id = v.supplier_id "
                       "WHERE v.rfq_id=%s", (rfq['id'],))
        invited = cursor.fetchall()
        if not invited or any(s['status'] != 'Active' or s['deleted_at'] for s in invited):
            raise ApiError('Cần mời ít nhất một nhà cung cấp và mọi nhà cung cấp phải đang hoạt động', 409)
        cursor.execute("UPDATE rfq SET status='Published', published_at=%s WHERE id=%s", (utc_now(), rfq['id']))
        audit(cursor, 'RFQ_PUBLISHED', entity_type='rfq', entity_id=rfqid)
        return jsonify({'message': 'Đã phát hành yêu cầu báo giá', 'RFQID': rfqid})
    return admin_transaction(work)


@app.route('/api/rfqs/<rfqid>/close', methods=['POST'])
@limiter.limit("20 per minute")
def close_rfq(rfqid):
    def work(cursor):
        reason = required_reason(rfq_body({'Reason'}))
        rfq = find_rfq(cursor, rfqid, lock=True)
        if rfq_status(rfq) != 'Published':
            raise ApiError('Chỉ đóng sớm được RFQ đang nhận báo giá', 409)
        cursor.execute("UPDATE rfq SET status='Closed', closed_at=%s, close_reason=%s WHERE id=%s",
                       (utc_now(), reason, rfq['id']))
        audit(cursor, 'RFQ_CLOSED_EARLY', entity_type='rfq', entity_id=rfqid, detail=reason)
        return jsonify({'message': 'Đã đóng nhận báo giá', 'RFQID': rfqid})
    return admin_transaction(work)


@app.route('/api/rfqs/<rfqid>/cancel', methods=['POST'])
@limiter.limit("20 per minute")
def cancel_rfq(rfqid):
    def work(cursor):
        reason = required_reason(rfq_body({'Reason'}))
        rfq = find_rfq(cursor, rfqid, lock=True)
        if rfq['status'] in ('Awarded', 'Cancelled'):
            raise ApiError(f'Không hủy được RFQ ở trạng thái {rfq["status"]}', 409)
        cursor.execute("UPDATE rfq SET status='Cancelled', close_reason=%s WHERE id=%s", (reason, rfq['id']))
        audit(cursor, 'RFQ_CANCELLED', entity_type='rfq', entity_id=rfqid, detail=reason)
        return jsonify({'message': 'Đã hủy yêu cầu báo giá', 'RFQID': rfqid})
    return admin_transaction(work)


@app.route('/api/rfqs/<rfqid>/award', methods=['POST'])
@limiter.limit("20 per minute")
def award_rfq(rfqid):
    def work(cursor):
        data = rfq_body({'QuoteID', 'Reason'})
        reason = required_reason(data)
        try:
            quote_id = parse_int(data.get('QuoteID'))
        except (TypeError, ValueError):
            raise ApiError('QuoteID không hợp lệ', 400)
        rfq = find_rfq(cursor, rfqid, lock=True)
        award = rfq_award_of(cursor, rfq['id'])
        if award:
            if award['quote_id'] != quote_id:
                raise ApiError(f'RFQ đã trao thầu cho báo giá khác (đơn {award["po_code"]})', 409)
            return jsonify({'message': 'RFQ đã được trao thầu trước đó', 'POID': award['po_code']}), 200
        if rfq_status(rfq) != 'Closed':
            raise ApiError('Chỉ trao thầu khi RFQ đã đóng nhận báo giá', 409)
        user_id = user_id_by_username(cursor, current_identity())
        denied = self_approval_response(rfq['created_by_user_id'], user_id)
        if denied:
            return denied
        quotes = rfq_quotes(cursor, rfq['id'])
        quote = next((q for q in quotes if q['id'] == quote_id), None)
        if not quote:
            raise ApiError('Không tìm thấy báo giá của RFQ này', 404)
        if quote not in latest_quotes(quotes):
            raise ApiError('Nhà cung cấp đã nộp bản mới hơn; chỉ chọn được bản mới nhất', 409)
        issues = quote_issues(quote)
        if issues:
            raise ApiError('Báo giá không chọn được: ' + '; '.join(issues), 409)
        if rfq['pr_id']:
            cursor.execute("SELECT status FROM purchase_requisition WHERE id=%s FOR UPDATE", (rfq['pr_id'],))
            state = cursor.fetchone()['status']
            cursor.execute("SELECT 1 FROM purchase_order WHERE pr_id=%s AND status <> 'Cancelled' LIMIT 1",
                           (rfq['pr_id'],))
            if state != 'Approved' or cursor.fetchone():
                raise ApiError('Yêu cầu mua nguồn không còn chờ đặt hàng (đã có đơn mua hoặc đổi trạng thái)', 409)
        prices = {l['line_no']: l for l in quote['lines']}
        lines = [{'product_id': i['product_id'], 'sku': i['sku'], 'Quantity': i['quantity'],
                  'UnitPrice': prices[i['line_no']]['unit_price'], 'vat': prices[i['line_no']]['vat_rate']}
                 for i in rfq_items(cursor, rfq['id'])]
        poid, po_pk = insert_purchase_order(
            cursor, lines, supplier_pk=quote['supplier_id'], pr_pk=rfq['pr_id'], warehouse_pk=rfq['warehouse_id'],
            order_date=date.today().isoformat(), expected_date=quote['delivery_date'], shipping_fee=0,
            note=f'Trao thầu {rfqid}')
        if rfq['pr_id']:
            cursor.execute("UPDATE purchase_requisition SET status='Converted' WHERE id=%s", (rfq['pr_id'],))
        cursor.execute("INSERT INTO rfq_award (rfq_id, quote_id, po_id, reason, awarded_by_user_id) "
                       "VALUES (%s, %s, %s, %s, %s)", (rfq['id'], quote_id, po_pk, reason, user_id))
        cursor.execute("UPDATE rfq SET status='Awarded' WHERE id=%s", (rfq['id'],))
        audit(cursor, 'RFQ_AWARDED', entity_type='rfq', entity_id=rfqid,
              detail=f'Quote={quote_id} PO={poid} Reason={reason}'[:255])
        return jsonify({'message': f'Đã trao thầu và tạo đơn mua {poid}', 'POID': poid}), 201
    return admin_transaction(work)


# ── Cổng nhà cung cấp: báo giá ─────────────────────────────────────────────
def supplier_rfq(cursor, code, supplier_pk, lock=False):
    """RFQ đã phát hành và có mời nhà cung cấp này; còn lại trả 404 như không tồn tại."""
    rfq = find_rfq(cursor, code, lock=lock)
    cursor.execute("SELECT 1 FROM rfq_invite WHERE rfq_id=%s AND supplier_id=%s", (rfq['id'], supplier_pk))
    if not cursor.fetchone() or not rfq['published_at']:
        raise ApiError('Không tìm thấy yêu cầu báo giá', 404)
    return rfq


def supplier_rfq_view(cursor, rfq, supplier_pk):
    status, poid = rfq_status(rfq), None
    if status == 'Published':
        status = 'Open'
    elif status == 'Awarded':
        award = rfq_award_of(cursor, rfq['id'])
        won = award['supplier_pk'] == supplier_pk
        status = 'Won' if won else 'Lost'
        if won and (award['sent_at'] or award['po_status'] in ('Partially_Received', 'Received')):
            poid = award['po_code']
    return {'RFQID': rfq['code'], 'Title': rfq['title'], 'Deadline': utc_iso(rfq['deadline']), 'Status': status,
            'POID': poid, 'Items': [rfq_item_view(i) for i in rfq_items(cursor, rfq['id'])],
            'Quotes': [quote_view(q) for q in rfq_quotes(cursor, rfq['id'], supplier_pk)]}


@app.route('/api/supplier/rfqs', methods=['GET'])
@limiter.limit("30 per minute")
def supplier_list_rfqs():
    def work(cursor):
        supplier_pk = supplier_pk_of_session(cursor)
        cursor.execute("SELECT r.code FROM rfq r JOIN rfq_invite v ON v.rfq_id = r.id "
                       "WHERE v.supplier_id=%s AND r.published_at IS NOT NULL ORDER BY r.deadline DESC, r.id DESC",
                       (supplier_pk,))
        codes = [r['code'] for r in cursor.fetchall()]
        return jsonify(json_safe([supplier_rfq_view(cursor, find_rfq(cursor, c), supplier_pk) for c in codes]))
    return run_transaction(work)


@app.route('/api/supplier/rfqs/<rfqid>', methods=['GET'])
@limiter.limit("60 per minute")
def supplier_get_rfq(rfqid):
    def work(cursor):
        supplier_pk = supplier_pk_of_session(cursor)
        rfq = supplier_rfq(cursor, rfqid, supplier_pk)
        return jsonify(json_safe(supplier_rfq_view(cursor, rfq, supplier_pk)))
    return run_transaction(work)


def parse_quote_lines(raw, items):
    """[{LineNo, UnitPrice, VatRate?, MinQuantity?}] phủ đủ mọi dòng -> {rfq_item_id: (giá, VAT, số tối thiểu)}."""
    if not isinstance(raw, list) or not all(isinstance(e, dict) for e in raw):
        raise ApiError('Items không hợp lệ', 400)
    by_line = {i['line_no']: i for i in items}
    parsed = {}
    for entry in raw:
        try:
            item = by_line[parse_int(entry.get('LineNo'))]
            price = to_money(entry.get('UnitPrice'), 'UnitPrice')
            rate = item['rate'] if entry.get('VatRate') in (None, '') else to_money(entry['VatRate'], 'VatRate')
            minimum = 0 if entry.get('MinQuantity') in (None, '') else parse_int(entry['MinQuantity'])
        except (KeyError, TypeError, ValueError):
            raise ApiError('Dòng báo giá không hợp lệ (LineNo, UnitPrice, VatRate, MinQuantity)', 400)
        if price <= 0 or not 0 <= rate <= 100 or not 0 <= minimum <= 1_000_000_000 or item['id'] in parsed:
            raise ApiError(f"Dòng {item['line_no']}: giá phải > 0, VAT 0-100, số tối thiểu >= 0, không lặp", 400)
        parsed[item['id']] = (price, Decimal(rate).quantize(Decimal('0.01')), minimum)
    if len(parsed) != len(items):
        raise ApiError('Cần báo giá đủ mọi dòng', 400)
    return parsed


@app.route('/api/supplier/rfqs/<rfqid>/quotes', methods=['POST'])
@limiter.limit("20 per minute")
def supplier_submit_quote(rfqid):
    def work(cursor):
        data = rfq_body({'DeliveryDate', 'LeadTimeDays', 'Note', 'Items'})
        supplier_pk = supplier_pk_of_session(cursor)
        rfq = supplier_rfq(cursor, rfqid, supplier_pk, lock=True)
        if rfq_status(rfq) != 'Published':
            raise ApiError('RFQ không còn nhận báo giá', 409)
        try:
            delivery = optional_date(data.get('DeliveryDate'), 'DeliveryDate', date.today().isoformat())
            lead = None if data.get('LeadTimeDays') in (None, '') else parse_int(data['LeadTimeDays'])
        except (TypeError, ValueError) as e:
            raise ApiError(str(e), 400)
        if not delivery or (lead is not None and not 0 <= lead <= 3650):
            raise ApiError('Cần DeliveryDate; LeadTimeDays (nếu có) từ 0 đến 3650', 400)
        note = str(data.get('Note') or '').strip()[:255] or None
        items = rfq_items(cursor, rfq['id'])
        lines = parse_quote_lines(data.get('Items'), items)
        history = rfq_quotes(cursor, rfq['id'], supplier_pk)
        last = history[-1] if history else None
        if last:        # bấm gửi lại y hệt thì không sinh phiên bản mới
            line_nos = {i['id']: i['line_no'] for i in items}
            old = {l['line_no']: (l['unit_price'], l['vat_rate'], l['min_quantity']) for l in last['lines']}
            same = (last['delivery_date'].isoformat() == delivery and last['lead_time_days'] == lead
                    and last['note'] == note and old == {line_nos[k]: v for k, v in lines.items()})
            if same:
                return jsonify({'message': 'Báo giá này đã được ghi nhận', 'QuoteID': last['id'],
                                'Version': last['version']}), 200
        version = last['version'] + 1 if last else 1
        cursor.execute("""
            INSERT INTO quote (rfq_id, supplier_id, version, delivery_date, lead_time_days, note,
                               submitted_by_user_id, submitted_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (rfq['id'], supplier_pk, version, delivery, lead, note,
              user_id_by_username(cursor, current_identity()), utc_now()))
        quote_id = cursor.lastrowid
        for rfq_item_id, (price, rate, minimum) in lines.items():
            cursor.execute("INSERT INTO quote_item (quote_id, rfq_item_id, unit_price, vat_rate, min_quantity) "
                           "VALUES (%s, %s, %s, %s, %s)", (quote_id, rfq_item_id, price, rate, minimum))
        audit(cursor, 'QUOTE_SUBMITTED', entity_type='rfq', entity_id=rfqid, detail=f'Version={version}')
        return jsonify({'message': f'Đã gửi báo giá (phiên bản {version})', 'QuoteID': quote_id,
                        'Version': version}), 201
    return run_transaction(work)


# ══════════════════════════════════════════════════════
#  Phase 3.3: giao hàng nhiều đợt
# ══════════════════════════════════════════════════════

SHIPMENT_STEPS = ('Draft', 'Picking', 'Packed', 'Dispatched', 'Delivered')
OPEN_SHIPMENT = "('Draft','Picking','Packed')"
SHIPPED_SHIPMENT = "('Dispatched','Delivered')"


def shipment_event(cursor, shipment_pk, old, new, user_id, note=None):
    cursor.execute("INSERT INTO shipment_event (shipment_id, from_status, to_status, note, changed_by_user_id) "
                   "VALUES (%s, %s, %s, %s, %s)", (shipment_pk, old, new, note, user_id))


def insert_shipment(cursor, order_pk, warehouse_id, status, quantities, user_id):
    """quantities: [(order_item_id, số lượng)]."""
    code = next_code(cursor, 'SHP', 'SHP')
    cursor.execute("""
        INSERT INTO sales_shipment (code, order_id, warehouse_id, status, shipped_at, shipped_by_user_id)
        VALUES (%s, %s, %s, %s, IF(%s = 'Dispatched', NOW(), NULL), %s)
    """, (code, order_pk, warehouse_id, status, status, user_id if status == 'Dispatched' else None))
    shipment_pk = cursor.lastrowid
    for item_id, quantity in quantities:
        cursor.execute("INSERT INTO sales_shipment_item (shipment_id, order_id, order_item_id, quantity) "
                       "VALUES (%s, %s, %s, %s)", (shipment_pk, order_pk, item_id, quantity))
    shipment_event(cursor, shipment_pk, None, status, user_id)
    return shipment_pk, code


def shipment_quantities(cursor, order_pk, statuses):
    """{(order_item_id, warehouse_id): số lượng} trong các đợt ở nhóm trạng thái."""
    cursor.execute(f"""
        SELECT si.order_item_id, s.warehouse_id, SUM(si.quantity) AS n
        FROM sales_shipment_item si JOIN sales_shipment s ON s.id = si.shipment_id
        WHERE s.order_id=%s AND s.status IN {statuses}
        GROUP BY si.order_item_id, s.warehouse_id
    """, (order_pk,))
    return {(r['order_item_id'], r['warehouse_id']): int(r['n']) for r in cursor.fetchall()}


def held_quantities(cursor, order_pk):
    cursor.execute("""
        SELECT r.order_item_id, r.warehouse_id, SUM(r.quantity) AS n
        FROM stock_reservation r JOIN sales_order_item i ON i.id = r.order_item_id
        WHERE i.order_id=%s AND r.status='Active' GROUP BY r.order_item_id, r.warehouse_id
    """, (order_pk,))
    return {(r['order_item_id'], r['warehouse_id']): int(r['n']) for r in cursor.fetchall()}


def consume_reservation(cursor, order_item_id, warehouse_id, quantity):
    """Xuất một phần hàng đang giữ. Tách bản ghi để tổng Active vẫn bằng `reserved`."""
    cursor.execute("SELECT id, product_id, quantity, created_by_user_id FROM stock_reservation "
                   "WHERE order_item_id=%s AND warehouse_id=%s AND status='Active' ORDER BY id FOR UPDATE",
                   (order_item_id, warehouse_id))
    left = quantity
    for row in cursor.fetchall():
        take = min(left, int(row['quantity']))
        if not take:
            break
        cursor.execute("UPDATE stock_balance SET reserved = reserved - %s "
                       "WHERE warehouse_id=%s AND product_id=%s AND reserved >= %s",
                       (take, warehouse_id, row['product_id'], take))
        if cursor.rowcount != 1:
            raise RuntimeError(f'Lệch dữ liệu giữ hàng ở reservation {row["id"]}')
        if take == int(row['quantity']):
            cursor.execute("UPDATE stock_reservation SET status='Consumed', closed_at=NOW() WHERE id=%s", (row['id'],))
        else:
            cursor.execute("UPDATE stock_reservation SET quantity = quantity - %s WHERE id=%s", (take, row['id']))
            cursor.execute("INSERT INTO stock_reservation (order_item_id, warehouse_id, product_id, quantity, status, "
                           "closed_at, created_by_user_id) VALUES (%s, %s, %s, %s, 'Consumed', NOW(), %s)",
                           (order_item_id, warehouse_id, row['product_id'], take, row['created_by_user_id']))
        left -= take
    if left:
        raise ApiError('Phần giữ hàng không còn đủ cho đợt giao này', 409)


def ship_reserved_order(cursor, order_pk, order_code, user_id):
    """Hoàn tất đơn: xuất toàn bộ phần còn giữ, một phiếu cho mỗi kho."""
    per_warehouse = {}
    for r in supply.close_reservations(cursor, order_pk, 'Consumed'):
        per_warehouse.setdefault(r['warehouse_id'], []).append(r)
    for warehouse_id, rows in per_warehouse.items():
        totals = {}
        for r in rows:
            totals[r['order_item_id']] = totals.get(r['order_item_id'], 0) + int(r['quantity'])
        ship_pk, _ = insert_shipment(cursor, order_pk, warehouse_id, 'Dispatched', list(totals.items()), user_id)
        for r in rows:
            stock_change(cursor, r['product_id'], warehouse_id, -int(r['quantity']), 'SalesIssue', 'SalesShipment',
                         ship_pk, f'Xuất kho cho đơn {order_code}', user_id)


def open_shipments(cursor, order_pk):
    cursor.execute(f"SELECT id, status FROM sales_shipment WHERE order_id=%s AND status IN {OPEN_SHIPMENT} FOR UPDATE",
                   (order_pk,))
    return cursor.fetchall()


def cancel_open_shipments(cursor, order_pk, user_id, note):
    for shipment in open_shipments(cursor, order_pk):
        cursor.execute("UPDATE sales_shipment SET status='Cancelled' WHERE id=%s", (shipment['id'],))
        shipment_event(cursor, shipment['id'], shipment['status'], 'Cancelled', user_id, note)


def has_dispatched(cursor, order_pk):
    cursor.execute(f"SELECT 1 FROM sales_shipment WHERE order_id=%s AND status IN {SHIPPED_SHIPMENT} LIMIT 1",
                   (order_pk,))
    return cursor.fetchone() is not None


def locked_order(cursor, oid):
    cursor.execute("SELECT id, status FROM sales_order WHERE code=%s FOR UPDATE", (oid,))
    order = cursor.fetchone()
    if not order:
        raise ApiError('Không tìm thấy đơn hàng', 404)
    return order


@app.route('/api/orders/<oid>/shipments', methods=['GET'])
@limiter.limit("60 per minute")
def get_order_shipments(oid):
    claims = get_jwt()
    is_admin = claims.get('role') == 'admin'

    def work(cursor):
        order = find_order(cursor, oid, None if is_admin else claims_customer_code(claims))
        if not order or (not is_admin and not claims_customer_code(claims)):
            raise ApiError('Không tìm thấy đơn hàng', 404)
        cursor.execute("SELECT id, status FROM sales_order WHERE code=%s", (oid,))
        order = cursor.fetchone()
        lines = supply.order_lines(cursor, order['id'])
        shipped = shipment_quantities(cursor, order['id'], SHIPPED_SHIPMENT)
        planned = shipment_quantities(cursor, order['id'], OPEN_SHIPMENT)
        total = lambda source, item: sum(n for (i, _), n in source.items() if i == item)
        names = {}
        cursor.execute("SELECT i.id, p.name FROM sales_order_item i JOIN product p ON p.id = i.product_id "
                       "WHERE i.order_id=%s", (order['id'],))
        for r in cursor.fetchall():
            names[r['id']] = r['name']
        rows = [{'LineNo': l['line_no'], 'ProductID': l['sku'], 'ProductName': names.get(l['id']),
                 'Ordered': l['quantity'], 'Shipped': total(shipped, l['id']), 'Planned': total(planned, l['id']),
                 'Remaining': l['quantity'] - total(shipped, l['id'])} for l in lines]

        cursor.execute("""
            SELECT s.id, s.code, s.status, s.shipped_at, w.code AS warehouse
            FROM sales_shipment s JOIN warehouse w ON w.id = s.warehouse_id
            WHERE s.order_id=%s ORDER BY s.id
        """, (order['id'],))
        shipments = cursor.fetchall()
        cursor.execute("""
            SELECT si.shipment_id, i.line_no, si.quantity FROM sales_shipment_item si
            JOIN sales_order_item i ON i.id = si.order_item_id
            WHERE si.order_id=%s ORDER BY i.line_no
        """, (order['id'],))
        items = cursor.fetchall()
        history = []
        if is_admin:
            cursor.execute("""
                SELECT e.shipment_id, e.from_status, e.to_status, e.note, e.changed_at, u.username
                FROM shipment_event e JOIN sales_shipment s ON s.id = e.shipment_id
                LEFT JOIN app_user u ON u.id = e.changed_by_user_id
                WHERE s.order_id=%s ORDER BY e.id
            """, (order['id'],))
            history = cursor.fetchall()
        out = []
        for s in shipments:
            if not is_admin and s['status'] == 'Cancelled':
                continue
            entry = {'ShipmentID': s['code'], 'Status': s['status'], 'ShippedAt': s['shipped_at'],
                     'Items': [{'LineNo': i['line_no'], 'Quantity': i['quantity']} for i in items
                               if i['shipment_id'] == s['id']]}
            if is_admin:
                entry['WarehouseID'] = s['warehouse']
                entry['History'] = [{'From': e['from_status'], 'To': e['to_status'], 'Note': e['note'],
                                     'At': e['changed_at'], 'By': e['username']}
                                    for e in history if e['shipment_id'] == s['id']]
            out.append(entry)

        live = [s['status'] for s in shipments if s['status'] in ('Dispatched', 'Delivered')]
        if not live:
            state = 'NotShipped'
        elif order['status'] == 'Completed' or not any(r['Remaining'] for r in rows):
            state = 'Delivered' if all(x == 'Delivered' for x in live) else 'Shipped'
        else:
            state = 'PartiallyShipped'
        cursor.execute("SELECT reason, reduced_subtotal, reduced_vat, closed_at FROM sales_order_closure "
                       "WHERE order_id=%s", (order['id'],))
        closure = cursor.fetchone()
        body = {'OrderID': oid, 'OrderStatus': order['status'], 'State': state, 'Lines': rows, 'Shipments': out,
                'Closure': closure and {'Reason': closure['reason'], 'ReducedSubtotal': closure['reduced_subtotal'],
                                        'ReducedVat': closure['reduced_vat'], 'ClosedAt': closure['closed_at']}}
        if is_admin:
            held = held_quantities(cursor, order['id'])
            cursor.execute("SELECT id, code FROM warehouse")
            warehouses = {r['id']: r['code'] for r in cursor.fetchall()}
            line_no = {l['id']: l['line_no'] for l in lines}
            open_order = order['status'] in ('Accepted', 'Processing')
            body['Plannable'] = sorted(
                ({'LineNo': line_no[item], 'WarehouseID': warehouses[wh], 'Quantity': n - planned.get((item, wh), 0)}
                 for (item, wh), n in held.items() if open_order and n > planned.get((item, wh), 0)),
                key=lambda p: (p['WarehouseID'], p['LineNo']))
        return jsonify(json_safe(body))
    return run_transaction(work)


@app.route('/api/orders/<oid>/shipments', methods=['POST'])
@limiter.limit("30 per minute")
def create_shipment(oid):
    def work(cursor):
        data = rfq_body({'WarehouseID', 'Items'})
        order = locked_order(cursor, oid)
        if order['status'] not in ('Accepted', 'Processing'):
            raise ApiError(f'Không lập được đợt giao cho đơn ở trạng thái {order["status"]}', 409)
        warehouse_pk = id_of(cursor, 'warehouse', str(data.get('WarehouseID') or '').strip())
        if not warehouse_pk:
            raise ApiError('Kho không tồn tại', 400)
        raw = data.get('Items')
        if not isinstance(raw, list) or not raw:
            raise ApiError('Items phải là danh sách dòng cần giao', 400)
        by_line = {l['line_no']: l for l in supply.order_lines(cursor, order['id'])}
        held = held_quantities(cursor, order['id'])
        planned = shipment_quantities(cursor, order['id'], OPEN_SHIPMENT)
        quantities = {}
        for entry in raw:
            try:
                line_no, quantity = parse_int(entry.get('LineNo')), parse_int(entry.get('Quantity'))
            except (AttributeError, TypeError, ValueError):
                raise ApiError('Mỗi dòng cần LineNo và Quantity', 400)
            if quantity < 1:
                raise ApiError('Quantity phải lớn hơn 0', 400)
            line = by_line.get(line_no)
            if not line or line['id'] in quantities:
                raise ApiError(f'Dòng {line_no} không thuộc đơn hoặc bị lặp', 409)
            free = held.get((line['id'], warehouse_pk), 0) - planned.get((line['id'], warehouse_pk), 0)
            if quantity > free:
                raise ApiError(f'Dòng {line_no}: kho này chỉ còn {max(free, 0)} đang giữ chưa xếp đợt', 409)
            quantities[line['id']] = quantity
        user_id = user_id_by_username(cursor, current_identity())
        _, code = insert_shipment(cursor, order['id'], warehouse_pk, 'Draft', list(quantities.items()), user_id)
        cursor.execute("UPDATE sales_order SET status='Processing' WHERE id=%s", (order['id'],))
        audit(cursor, 'SHIPMENT_CREATED', entity_type='order', entity_id=oid, detail=f'Shipment={code}')
        return jsonify({'message': f'Đã lập đợt giao {code}', 'ShipmentID': code}), 201
    return admin_transaction(work)


@app.route('/api/shipments/<sid>/status', methods=['PATCH'])
@limiter.limit("30 per minute")
def update_shipment_status(sid):
    def work(cursor):
        data = rfq_body({'Status', 'Reason'})
        target = data.get('Status')
        if target not in SHIPMENT_STEPS[1:] + ('Cancelled',):
            raise ApiError('Status phải là Picking, Packed, Dispatched, Delivered hoặc Cancelled', 400)
        cursor.execute("SELECT s.id, s.order_id, o.code AS order_code FROM sales_shipment s "
                       "JOIN sales_order o ON o.id = s.order_id WHERE s.code=%s", (sid,))
        found = cursor.fetchone()
        if not found:
            raise ApiError('Không tìm thấy đợt giao', 404)
        order = locked_order(cursor, found['order_code'])      # khóa đơn trước, như mọi thao tác trên đơn
        cursor.execute("SELECT status, warehouse_id FROM sales_shipment WHERE id=%s FOR UPDATE", (found['id'],))
        shipment = cursor.fetchone()
        current = shipment['status']
        if current == target:
            return jsonify({'message': f'Đợt giao đã ở trạng thái {target}', 'ShipmentID': sid, 'Status': target})
        reason = None
        if target == 'Cancelled':
            reason = required_reason(data)
            if current not in ('Draft', 'Picking', 'Packed'):
                raise ApiError('Đợt đã xuất kho không hủy được; dùng chức năng trả hàng', 409)
        elif current not in SHIPMENT_STEPS or SHIPMENT_STEPS.index(target) != SHIPMENT_STEPS.index(current) + 1:
            raise ApiError(f'Không thể chuyển đợt giao từ {current} sang {target}', 409)
        user_id = user_id_by_username(cursor, current_identity())
        if target == 'Dispatched':
            if order['status'] not in ('Accepted', 'Processing'):
                raise ApiError(f'Đơn đang ở trạng thái {order["status"]}, không xuất kho được', 409)
            lines = {l['id']: l for l in supply.order_lines(cursor, order['id'])}
            supply.lock_products(cursor, [l['product_id'] for l in lines.values()])
            cursor.execute("SELECT order_item_id, quantity FROM sales_shipment_item WHERE shipment_id=%s",
                           (found['id'],))
            items = sorted(cursor.fetchall(), key=lambda i: lines[i['order_item_id']]['product_id'])
            for item in items:
                consume_reservation(cursor, item['order_item_id'], shipment['warehouse_id'], int(item['quantity']))
                stock_change(cursor, lines[item['order_item_id']]['product_id'], shipment['warehouse_id'],
                             -int(item['quantity']), 'SalesIssue', 'SalesShipment', found['id'],
                             f'Xuất kho {sid} cho đơn {found["order_code"]}', user_id)
            cursor.execute("UPDATE sales_shipment SET shipped_at=NOW(), shipped_by_user_id=%s WHERE id=%s",
                           (user_id, found['id']))
        cursor.execute("UPDATE sales_shipment SET status=%s WHERE id=%s", (target, found['id']))
        shipment_event(cursor, found['id'], current, target, user_id, reason)
        if target == 'Dispatched' and not held_quantities(cursor, order['id']):
            cursor.execute("UPDATE sales_order SET status='Completed' WHERE id=%s", (order['id'],))
            audit(cursor, 'ORDER_STATUS_CHANGED', entity_type='order', entity_id=found['order_code'],
                  from_status=order['status'], to_status='Completed', detail='Đã xuất đủ mọi đợt')
        audit(cursor, 'SHIPMENT_STATUS_CHANGED', entity_type='order', entity_id=found['order_code'],
              from_status=current, to_status=target, detail=f'Shipment={sid}')
        return jsonify({'message': 'Đã cập nhật đợt giao', 'ShipmentID': sid, 'Status': target})
    try:
        return admin_transaction(work)
    except ValueError as e:        # stock_change: tồn không đủ
        return jsonify({'error': str(e), 'code': 409}), 409


@app.route('/api/orders/<oid>/close-short', methods=['POST'])
@limiter.limit("10 per minute")
def close_order_short(oid):
    """D9: đã giao một phần, bỏ phần còn lại. Hóa đơn giữ nguyên, ghi khoản điều chỉnh giảm."""
    def work(cursor):
        reason = required_reason(rfq_body({'Reason'}))
        order = locked_order(cursor, oid)
        if (order['status'] not in ('Accepted', 'Processing') or not supply.has_reservations(cursor, order['id'])
                or not has_dispatched(cursor, order['id'])):
            raise ApiError('Chỉ đóng phần còn lại của đơn đang giao đã xuất ít nhất một đợt; '
                           'chưa xuất gì thì hủy đơn', 409)
        product_ids = [l['product_id'] for l in supply.order_lines(cursor, order['id'])]
        supply.lock_products(cursor, product_ids)
        user_id = user_id_by_username(cursor, current_identity())
        cancel_open_shipments(cursor, order['id'], user_id, f'Đóng đơn: {reason}'[:255])
        supply.close_reservations(cursor, order['id'], 'Released')
        cursor.execute("""
            SELECT i.quantity, i.line_net, i.vat_amount, f.shipped_qty
            FROM sales_order_item i JOIN v_so_item_fulfilment f ON f.order_item_id = i.id
            WHERE i.order_id=%s
        """, (order['id'],))
        subtotal, vat = Decimal(0), Decimal(0)
        for r in cursor.fetchall():
            missing = r['quantity'] - int(r['shipped_qty'])
            if missing > 0:
                share = lambda amount: (amount * missing / r['quantity']).quantize(Decimal('0.01'),
                                                                                  rounding=ROUND_HALF_UP)
                subtotal, vat = subtotal + share(r['line_net']), vat + share(r['vat_amount'])
        paid = finance.paid_for_order(cursor, order['id'])
        cursor.execute("SELECT grand_total FROM sales_invoice WHERE order_id=%s", (order['id'],))
        invoice = cursor.fetchone()
        if invoice and paid > invoice['grand_total'] - subtotal - vat:
            raise ApiError('Đã thu nhiều hơn số còn phải thu sau khi đóng: hủy bớt bút toán thu trước', 409)
        cursor.execute("INSERT INTO sales_order_closure (order_id, reason, reduced_subtotal, reduced_vat, "
                       "closed_by_user_id) VALUES (%s, %s, %s, %s, %s)", (order['id'], reason, subtotal, vat, user_id))
        cursor.execute("UPDATE sales_order SET status='Completed' WHERE id=%s", (order['id'],))
        affected = supply.recompute(cursor, product_ids, f'Đơn {oid} đóng phần còn lại', user_id)
        audit(cursor, 'ORDER_CLOSED_SHORT', entity_type='order', entity_id=oid, from_status=order['status'],
              to_status='Completed', detail=f'Reduced={subtotal + vat} Reason={reason}'[:255])
        return jsonify({'message': 'Đã đóng phần còn lại của đơn', 'OrderID': oid,
                        'ReducedTotal': float(subtotal + vat), 'AffectedPromises': affected})
    return admin_transaction(work)


# ══════════════════════════════════════════════════════
#  Phase 4.0: thu tiền và dữ liệu phân tích
# ══════════════════════════════════════════════════════

@app.route('/api/receivables', methods=['GET'])
@limiter.limit("60 per minute")
def get_receivables():
    return admin_transaction(lambda cursor: jsonify(json_safe(finance.receivables(cursor))))


@app.route('/api/invoices/<invoice_no>/payments', methods=['POST'])
@limiter.limit("60 per minute")
def add_payment(invoice_no):
    def work(cursor):
        data = rfq_body({'Amount', 'Method', 'ClientKey', 'ReferenceNo'})
        amount = finance.parse_amount(data.get('Amount'))
        client_key = str(data.get('ClientKey') or '').strip()
        if not re.fullmatch(r'[A-Za-z0-9-]{1,40}', client_key):
            raise ApiError('Cần ClientKey (1-40 ký tự chữ, số, gạch ngang) để chống ghi trùng', 400)
        if data.get('Method') == 'VNPAY':
            raise ApiError('Bút toán VNPay chỉ do hệ thống ghi từ kết quả của cổng', 400)
        payment_id, created = finance.record_payment(
            cursor, invoice_no, amount, str(data.get('Method') or ''), client_key,
            str(data.get('ReferenceNo') or '').strip()[:60] or None, user_id_by_username(cursor, current_identity()))
        if created:
            audit(cursor, 'PAYMENT_RECORDED', entity_type='invoice', entity_id=invoice_no,
                  detail=f'Amount={amount} Payment={payment_id}')
        return jsonify({'PaymentID': payment_id}), 201 if created else 200
    return admin_transaction(work)


@app.route('/api/payments/<int:payment_id>/void', methods=['POST'])
@limiter.limit("30 per minute")
def void_payment(payment_id):
    def work(cursor):
        reason = required_reason(rfq_body({'Reason'}))
        finance.void_payment(cursor, payment_id, reason, user_id_by_username(cursor, current_identity()))
        audit(cursor, 'PAYMENT_VOIDED', entity_type='payment', entity_id=str(payment_id), detail=reason)
        return jsonify({'message': 'Đã hủy bút toán thu'})
    return admin_transaction(work)


def own_customer_code():
    """None cho admin (xem mọi khách); khách/tổ chức chỉ thấy của mình."""
    claims = get_jwt()
    if claims.get('role') == 'admin':
        return None
    code = claims_customer_code(claims)
    if not code:
        raise ApiError('Tài khoản chưa thuộc tổ chức nào', 403)
    return code


@app.route('/api/orders/<oid>/payment', methods=['GET'])
@limiter.limit("60 per minute")
def get_order_payment(oid):
    def work(cursor):
        invoice = vnpay.invoice_of(cursor, oid, own_customer_code())
        if not invoice:
            raise ApiError('Đơn hàng chưa có hóa đơn', 404)
        cursor.execute(vnpay.SELECT + " WHERE t.invoice_id=%s ORDER BY t.id DESC LIMIT 10", (invoice['id'],))
        return jsonify(json_safe({'Enabled': bool(vnpay.config()), 'InvoiceNo': invoice['invoice_no'],
                                  'Outstanding': invoice['outstanding'],
                                  'Transactions': vnpay.present(cursor.fetchall())}))
    return run_transaction(work)


@app.route('/api/orders/<oid>/pay', methods=['POST'])
@limiter.limit("10 per minute")
def start_order_payment(oid):
    def work(cursor):
        cfg = vnpay.config()
        if not cfg:
            raise ApiError('Thanh toán trực tuyến chưa được bật', 503)
        invoice = vnpay.invoice_of(cursor, oid, own_customer_code(), lock_row=True)
        if not invoice:
            raise ApiError('Đơn hàng chưa có hóa đơn', 404)
        if invoice['outstanding'] <= 0:
            raise ApiError('Hóa đơn không còn số phải trả', 409)
        txn_ref, url = vnpay.create(cursor, cfg, invoice['id'], invoice['invoice_no'], invoice['outstanding'],
                                    user_id_by_username(cursor, current_identity()), request.remote_addr)
        audit(cursor, 'PAYMENT_STARTED', entity_type='invoice', entity_id=invoice['invoice_no'],
              detail=f"Txn={txn_ref} Amount={invoice['outstanding']}")
        return jsonify({'TxnRef': txn_ref, 'PaymentUrl': url}), 201
    return run_transaction(work)


@app.route('/api/payments/vnpay/ipn', methods=['GET'])
@limiter.limit("600 per minute")
def vnpay_ipn():
    """VNPay gọi máy chủ tới máy chủ. Luôn trả 200 + RspCode theo tài liệu của VNPay."""
    def work(cursor):
        code, message = vnpay.handle_ipn(cursor, vnpay.config(), request.args.to_dict())
        return jsonify({'RspCode': code, 'Message': message})
    try:
        return run_transaction(work)
    except Exception:
        app.logger.exception('VNPay IPN lỗi')
        return jsonify({'RspCode': '99', 'Message': 'Unknow error'})


@app.route('/api/payments/vnpay/result/<txn_ref>', methods=['GET'])
@limiter.limit("60 per minute")
def get_payment_result(txn_ref):
    def work(cursor):
        code = own_customer_code()
        cursor.execute(vnpay.SELECT + " WHERE t.txn_ref=%s", (txn_ref,))
        row = cursor.fetchone()
        if not row or (code is not None and row['CustomerID'] != code):
            raise ApiError('Không tìm thấy giao dịch', 404)
        return jsonify(json_safe(vnpay.present([row])[0]))
    return run_transaction(work)


@app.route('/api/payments/vnpay/transactions', methods=['GET'])
@limiter.limit("60 per minute")
def get_payment_transactions():
    def work(cursor):
        cursor.execute(vnpay.SELECT + " ORDER BY t.id DESC LIMIT 200")
        return jsonify(json_safe(vnpay.present(cursor.fetchall())))
    return admin_transaction(work)


@app.route('/api/payments/vnpay/transactions/<txn_ref>/reconcile', methods=['POST'])
@limiter.limit("20 per minute")
def reconcile_payment(txn_ref):
    cfg = vnpay.config()

    def find(cursor):
        cursor.execute("SELECT created_at FROM payment_transaction WHERE txn_ref=%s", (txn_ref,))
        return cursor.fetchone()
    found = admin_transaction(find)
    if not cfg:
        raise ApiError('Thanh toán trực tuyến chưa được bật', 503)
    if not found:
        raise ApiError('Không tìm thấy giao dịch', 404)
    reply = vnpay.query(cfg, txn_ref, found['created_at'], request.remote_addr)     # gọi mạng ngoài giao dịch DB
    if reply is None:
        return jsonify({'error': 'VNPay không trả lời hợp lệ, thử lại sau', 'code': 502}), 502

    def work(cursor):
        status = vnpay.apply_query(cursor, vnpay.lock(cursor, txn_ref), reply)
        audit(cursor, 'PAYMENT_RECONCILED', entity_type='payment_txn', entity_id=txn_ref, to_status=status)
        return jsonify({'Status': status})
    return admin_transaction(work)


@app.route('/api/demand', methods=['GET'])
@limiter.limit("60 per minute")
def get_demand():
    def work(cursor):
        weeks = request.args.get('Weeks', '26')
        if not re.fullmatch(r'[0-9]{1,3}', weeks) or not 1 <= int(weeks) <= 156:
            raise ApiError('Weeks phải từ 1 đến 156', 400)
        cursor.execute("SELECT id FROM product WHERE sku=%s", (request.args.get('ProductID', ''),))
        product = cursor.fetchone()
        if not product:
            raise ApiError('Không tìm thấy sản phẩm', 404)
        return jsonify(json_safe({'Weeks': demand.weekly(cursor, product['id'], int(weeks))}))
    return admin_transaction(work)


@app.route('/api/demand/lost', methods=['GET'])
@limiter.limit("60 per minute")
def get_lost_demand():
    return admin_transaction(lambda cursor: jsonify(json_safe(demand.lost(cursor))))


@app.route('/api/supplier-performance', methods=['GET'])
@limiter.limit("60 per minute")
def get_supplier_performance():
    def work(cursor):
        months = positive_int(request.args.get('months') or 12, 'months', 1, 60)
        sku = str(request.args.get('product_id') or '').strip()
        product = live_product(cursor, sku) if sku else None
        body = supplier_stats.scorecard(cursor, months, product['id'] if product else None)
        return jsonify(json_safe({**body, 'ProductID': product['sku'] if product else None}))
    return admin_transaction(work)


@app.route('/api/supplier-performance/prices', methods=['GET'])
@limiter.limit("60 per minute")
def get_supplier_prices():
    def work(cursor):
        sku = str(request.args.get('product_id') or '').strip()
        if not sku:
            raise ApiError('Cần product_id', 400)
        return jsonify(json_safe(supplier_stats.price_history(cursor, live_product(cursor, sku)['id'])))
    return admin_transaction(work)


@app.route('/api/replenishment', methods=['GET'])
@limiter.limit("30 per minute")
def get_replenishment():
    return admin_transaction(lambda cursor: jsonify(json_safe(replenishment.suggestions(cursor))))


@app.route('/api/replenishment/decisions', methods=['GET'])
@limiter.limit("60 per minute")
def get_replenishment_decisions():
    return admin_transaction(lambda cursor: jsonify(json_safe(replenishment.decisions(cursor))))


def replenishment_product(cursor, sku):
    product = replenishment.product_row(cursor, sku)
    if not product:
        raise ApiError(f'Sản phẩm không tồn tại hoặc đã ngừng: {sku}', 404)
    return product


@app.route('/api/replenishment/<sku>/policy', methods=['PUT'])
@limiter.limit("30 per minute")
def put_replenishment_policy(sku):
    err = admin_required()
    if err: return err
    clean, err_msg = extract_whitelisted_fields(request.get_json(silent=True) or {},
                                                set(replenishment.DEFAULT_POLICY))
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    def work(cursor):
        product = replenishment_product(cursor, sku)
        minimum = positive_int(clean.get('MinOrderQty'), 'MinOrderQty')
        pack = positive_int(clean.get('PackSize'), 'PackSize')
        level = positive_int(clean.get('ServiceLevel'), 'ServiceLevel', 90, 99)
        if level not in replenishment.Z:
            raise ApiError('ServiceLevel chỉ nhận 90, 95 hoặc 99', 400)
        review = positive_int(clean.get('ReviewDays'), 'ReviewDays', 1, 365)
        cursor.execute("INSERT INTO replenishment_policy (product_id, min_order_qty, pack_size, service_level, "
                       "review_days) VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE min_order_qty=%s, "
                       "pack_size=%s, service_level=%s, review_days=%s",
                       (product['id'], minimum, pack, level, review, minimum, pack, level, review))
        audit(cursor, 'REPLENISHMENT_POLICY_SET', entity_type='product', entity_id=sku,
              detail=f'MOQ={minimum} Pack={pack} Level={level} Review={review}')
        return jsonify({'message': 'Đã lưu thông số đặt hàng'})
    return run_transaction(work)


@app.route('/api/replenishment/<sku>/decision', methods=['POST'])
@limiter.limit("30 per minute")
def post_replenishment_decision(sku):
    """Nhận đề xuất -> đúng một PR chờ duyệt (không tạo PO); bỏ qua -> ghi lý do."""
    err = admin_required()
    if err: return err
    clean, err_msg = extract_whitelisted_fields(request.get_json(silent=True) or {},
                                                {'Decision', 'Quantity', 'Reason', 'ClientKey'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    def work(cursor):
        choice = clean.get('Decision')
        if choice not in ('Accept', 'Dismiss'):
            raise ApiError('Decision phải là Accept hoặc Dismiss', 400)
        key = str(clean.get('ClientKey') or '').strip()
        if not key or len(key) > 64:
            raise ApiError('Cần ClientKey (tối đa 64 ký tự)', 400)
        product = replenishment_product(cursor, sku)
        supply.lock_products(cursor, [product['id']])      # hai người cùng bấm thì xếp hàng
        cursor.execute("SELECT d.product_id, r.code AS prid FROM replenishment_decision d "
                       "LEFT JOIN purchase_requisition r ON r.id=d.pr_id WHERE d.client_key=%s", (key,))
        done = cursor.fetchone()
        if done:
            if done['product_id'] != product['id']:
                raise ApiError('ClientKey đã dùng cho sản phẩm khác', 409)
            return jsonify({'message': 'Đã ghi quyết định trước đó', 'PRID': done['prid']}), 200
        item = replenishment.evaluate(cursor, product)
        reason = str(clean.get('Reason') or '').strip()[:255] or None
        user_id = user_id_by_username(cursor, current_identity())
        prid, pr_pk, quantity = None, None, 0
        if choice == 'Dismiss':
            if not reason:
                raise ApiError('Cần nhập Reason (lý do bỏ qua)', 400)
        else:
            if item['Manufactured']:
                raise ApiError('Sản phẩm tự sản xuất: dùng trang Sản xuất (CTP) thay vì yêu cầu mua', 409)
            if item['Status'] != 'REORDER':
                raise ApiError('Sản phẩm không còn cần đặt thêm (có thể đã có yêu cầu mua)', 409)
            raw = clean.get('Quantity')
            quantity = positive_int(item['SuggestedQuantity'] if raw in (None, '') else raw, 'Quantity')
            prid = next_code(cursor, 'PR', 'PR')
            cursor.execute("INSERT INTO purchase_requisition (code, requested_by_user_id, status, reason) "
                           "VALUES (%s, %s, 'Pending_Approval', %s)",
                           (prid, user_id, reason or f'Đề xuất nhập hàng {sku}'))
            pr_pk = cursor.lastrowid
            cursor.execute("INSERT INTO purchase_requisition_item (pr_id, line_no, product_id, quantity) "
                           "VALUES (%s, 1, %s, %s)", (pr_pk, product['id'], quantity))
            approvals.submit(cursor, 'PR', pr_pk, user_id)
            audit(cursor, 'PR_CREATED', entity_type='pr', entity_id=prid, detail=f'Replenishment of {sku}')
        cursor.execute("INSERT INTO replenishment_decision (product_id, decision, suggested_qty, quantity, reason, "
                       "inputs, pr_id, client_key, decided_by_user_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                       (product['id'], 'Accepted' if choice == 'Accept' else 'Dismissed', item['SuggestedQuantity'],
                        quantity, reason, json.dumps(json_safe(item), ensure_ascii=False), pr_pk, key, user_id))
        message = f'Đã tạo yêu cầu mua {prid}' if prid else 'Đã bỏ qua đề xuất'
        return jsonify({'message': message, 'PRID': prid}), 201
    return run_transaction(work)


def current_user_id(cursor):
    return user_id_by_username(cursor, current_identity())


def admin_body(allowed):
    clean, err_msg = extract_whitelisted_fields(request.get_json(silent=True) or {}, allowed)
    if err_msg:
        raise ApiError(err_msg, 400)
    return clean


@app.route('/api/workflows', methods=['GET'])
@limiter.limit("60 per minute")
def get_workflows():
    return admin_transaction(lambda cursor: jsonify(json_safe(approvals.definitions(cursor))))


@app.route('/api/workflows', methods=['POST'])
@limiter.limit("20 per minute")
def publish_workflow():
    def work(cursor):
        data = admin_body({'DocType', 'Steps'})
        doc_type = str(data.get('DocType') or '')
        version = approvals.publish(cursor, doc_type, data.get('Steps'), current_user_id(cursor))
        audit(cursor, 'WORKFLOW_PUBLISHED', entity_type='workflow', entity_id=doc_type,
              detail=f"v{version} {json.dumps(data.get('Steps'), ensure_ascii=False)}"[:255])
        return jsonify({'message': f'Đã bật phiên bản {version}', 'Version': version}), 201
    return admin_transaction(work)


@app.route('/api/workflows/<doc_type>/disable', methods=['POST'])
@limiter.limit("20 per minute")
def disable_workflow(doc_type):
    def work(cursor):
        approvals.disable(cursor, doc_type)
        audit(cursor, 'WORKFLOW_DISABLED', entity_type='workflow', entity_id=doc_type)
        return jsonify({'message': 'Đã tắt quy trình; chứng từ đang chờ vẫn theo quy trình cũ của nó'})
    return admin_transaction(work)


@app.route('/api/approvals', methods=['GET'])
@limiter.limit("60 per minute")
def get_approvals():
    return admin_transaction(lambda cursor: jsonify(json_safe(approvals.inbox(cursor, current_user_id(cursor)))))


@app.route('/api/approvals/<int:approval_id>', methods=['GET'])
@limiter.limit("60 per minute")
def get_approval(approval_id):
    return admin_transaction(lambda cursor: jsonify(json_safe({'History': approvals.history(cursor, approval_id)})))


@app.route('/api/approvals/<int:approval_id>/decision', methods=['POST'])
@limiter.limit("30 per minute")
def decide_approval(approval_id):
    def work(cursor):
        data = admin_body({'Decision', 'StepNo', 'Note'})
        cursor.execute("SELECT doc_type, doc_id FROM approval_instance WHERE id=%s", (approval_id,))
        ref = cursor.fetchone()
        if not ref:
            raise ApiError('Không tìm thấy hồ sơ duyệt', 404)
        # khóa chứng từ trước, hồ sơ sau (cùng thứ tự với các thao tác khác trên chứng từ)
        table = 'purchase_requisition' if ref['doc_type'] == 'PR' else 'purchase_order'
        cursor.execute(f"SELECT * FROM {table} WHERE id=%s FOR UPDATE", (ref['doc_id'],))
        document = cursor.fetchone()
        instance = approvals.latest(cursor, ref['doc_type'], ref['doc_id'], lock=True)
        if not instance or instance['id'] != approval_id or instance['status'] != 'Pending':
            raise ApiError('Hồ sơ này không còn chờ duyệt', 409)
        note = str(data.get('Note') or '').strip()[:255] or None
        user_id = current_user_id(cursor)
        state, step_no, total = approvals.decide(cursor, instance, data.get('Decision'), user_id, note,
                                                 positive_int(data.get('StepNo'), 'StepNo', 1, approvals.MAX_STEPS))
        if ref['doc_type'] == 'PR' and state != 'Pending':
            if state == 'Approved':
                cursor.execute("UPDATE purchase_requisition SET status='Approved', approved_by_user_id=%s, "
                               "approved_at=NOW() WHERE id=%s", (user_id, document['id']))
            else:
                cursor.execute("UPDATE purchase_requisition SET status=%s WHERE id=%s",
                               ('Rejected' if state == 'Rejected' else 'Draft', document['id']))
        elif ref['doc_type'] == 'PO' and state == 'Rejected':
            cancel_purchase_order(cursor, document, document['code'])
        audit(cursor, 'APPROVAL_DECIDED', entity_type=ref['doc_type'].lower(), entity_id=document['code'],
              to_status=state, detail=f'Step {step_no}/{total} {note or ""}'[:255])
        message = f'Đã duyệt bước {step_no}/{total}' if state == 'Pending' else 'Đã ghi quyết định'
        return jsonify({'message': message, 'Status': state})
    return admin_transaction(work)


@app.route('/api/purchase-requisitions/<prid>/resubmit', methods=['POST'])
@limiter.limit("20 per minute")
def resubmit_purchase_requisition(prid):
    def work(cursor):
        data = admin_body({'Items'})
        cursor.execute("SELECT id, status, requested_by_user_id FROM purchase_requisition WHERE code=%s FOR UPDATE",
                       (prid,))
        pr = cursor.fetchone()
        if not pr:
            raise ApiError('Không tìm thấy yêu cầu mua hàng', 404)
        user_id = current_user_id(cursor)
        if pr['requested_by_user_id'] != user_id:
            raise ApiError('Chỉ người tạo được sửa và trình lại', 403)
        instance = approvals.latest(cursor, 'PR', pr['id'], lock=True)
        if pr['status'] != 'Draft' or not instance or instance['status'] != 'Returned':
            raise ApiError('Chỉ trình lại được yêu cầu đã bị trả lại', 409)
        items = data.get('Items')
        if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
            raise ApiError('Items phải là danh sách {LineNo, Quantity}', 400)
        for entry in items:
            line_no = positive_int(entry.get('LineNo'), 'LineNo', 1, 50)
            quantity = positive_int(entry.get('Quantity'), 'Quantity')
            cursor.execute("SELECT id FROM purchase_requisition_item WHERE pr_id=%s AND line_no=%s",
                           (pr['id'], line_no))
            line = cursor.fetchone()
            if not line:
                raise ApiError(f'Không có dòng {line_no}', 400)
            cursor.execute("UPDATE purchase_requisition_item SET quantity=%s WHERE id=%s", (quantity, line['id']))
            cursor.execute("UPDATE purchase_requisition_source SET quantity=%s WHERE pr_item_id=%s",
                           (quantity, line['id']))
        cursor.execute("UPDATE purchase_requisition SET status='Pending_Approval' WHERE id=%s", (pr['id'],))
        approvals.submit(cursor, 'PR', pr['id'], user_id)
        audit(cursor, 'PR_RESUBMITTED', entity_type='pr', entity_id=str(prid)[:40])
        return jsonify({'message': 'Đã trình lại', 'PRID': prid})
    return admin_transaction(work)


@app.route('/api/delegations', methods=['GET'])
@limiter.limit("60 per minute")
def get_delegations():
    def work(cursor):
        user_id = current_user_id(cursor)
        return jsonify(json_safe({'Delegations': approvals.delegations(cursor, user_id),
                                  'Users': list(approvals.admins(cursor))}))
    return admin_transaction(work)


@app.route('/api/delegations', methods=['POST'])
@limiter.limit("20 per minute")
def add_delegation():
    def work(cursor):
        data = admin_body({'ToUser', 'StartDate', 'EndDate', 'Reason'})
        new_id = approvals.delegate(cursor, current_user_id(cursor), str(data.get('ToUser') or ''),
                                    data.get('StartDate'), data.get('EndDate'),
                                    str(data.get('Reason') or '').strip()[:255])
        audit(cursor, 'DELEGATION_CREATED', entity_type='delegation', entity_id=str(new_id),
              detail=f"To {data.get('ToUser')} {data.get('StartDate')}..{data.get('EndDate')}")
        return jsonify({'message': 'Đã ủy quyền', 'DelegationID': new_id}), 201
    return admin_transaction(work)


@app.route('/api/delegations/<int:delegation_id>/revoke', methods=['POST'])
@limiter.limit("20 per minute")
def revoke_delegation(delegation_id):
    def work(cursor):
        approvals.revoke(cursor, delegation_id, current_user_id(cursor))
        audit(cursor, 'DELEGATION_REVOKED', entity_type='delegation', entity_id=str(delegation_id))
        return jsonify({'message': 'Đã thu hồi ủy quyền'})
    return admin_transaction(work)


@app.route('/api/lead-times', methods=['GET'])
@limiter.limit("60 per minute")
def get_lead_times():
    return admin_transaction(lambda cursor: jsonify(json_safe(demand.lead_times(cursor))))


# ══════════════════════════════════════════════════════
#  PHASE 4.4: CTP và lệnh sản xuất
# ══════════════════════════════════════════════════════

def positive_int(value, field, minimum=1, maximum=1_000_000):
    try:
        number = parse_int(value)
    except ValueError:
        raise ApiError(f'{field} phải là số nguyên', 400)
    if not minimum <= number <= maximum:
        raise ApiError(f'{field} phải từ {minimum} đến {maximum}', 400)
    return number


def live_product(cursor, sku):
    cursor.execute("SELECT id, sku, tracking_mode FROM product WHERE sku=%s AND deleted_at IS NULL", (sku,))
    product = cursor.fetchone()
    if not product:
        raise ApiError(f'Sản phẩm không tồn tại: {sku}', 404)
    return product


@app.route('/api/work-centers', methods=['GET'])
@limiter.limit("60 per minute")
def get_work_centers():
    def work(cursor):
        cursor.execute("SELECT w.code AS WorkCenterID, w.name AS Name, h.code AS WarehouseID, "
                       "w.minutes_per_day AS MinutesPerDay FROM work_center w JOIN warehouse h ON h.id=w.warehouse_id "
                       "ORDER BY w.code")
        return jsonify(json_safe(cursor.fetchall()))
    return admin_transaction(work)


@app.route('/api/work-centers', methods=['POST'])
@limiter.limit("20 per minute")
def add_work_center():
    def work(cursor):
        data = rfq_body({'WorkCenterID', 'Name', 'WarehouseID', 'MinutesPerDay'})
        code, name = str(data.get('WorkCenterID') or '').strip(), str(data.get('Name') or '').strip()
        if not re.fullmatch(r'[A-Za-z0-9._-]{1,30}', code) or not name:
            raise ApiError('WorkCenterID (chữ, số, . _ -) và Name là bắt buộc', 400)
        minutes = positive_int(data.get('MinutesPerDay'), 'MinutesPerDay', 1, 1440)
        warehouse = id_of(cursor, 'warehouse', str(data.get('WarehouseID') or ''))
        if not warehouse or warehouse in supply.inactive_warehouses(cursor):
            raise ApiError('Kho không tồn tại hoặc đã ngừng hoạt động', 400)
        cursor.execute("SELECT 1 FROM work_center WHERE code=%s", (code,))
        if cursor.fetchone():
            raise ApiError('Mã tổ máy đã tồn tại', 409)
        cursor.execute("INSERT INTO work_center (code, name, warehouse_id, minutes_per_day) VALUES (%s,%s,%s,%s)",
                       (code, name[:150], warehouse, minutes))
        audit(cursor, 'WORK_CENTER_CREATED', entity_type='work_center', entity_id=code)
        return jsonify({'WorkCenterID': code}), 201
    return admin_transaction(work)


@app.route('/api/work-centers/<code>', methods=['PUT'])
@limiter.limit("20 per minute")
def update_work_center(code):
    def work(cursor):
        data = rfq_body({'Name', 'MinutesPerDay'})
        name = str(data.get('Name') or '').strip()
        if not name:
            raise ApiError('Name là bắt buộc', 400)
        minutes = positive_int(data.get('MinutesPerDay'), 'MinutesPerDay', 1, 1440)
        cursor.execute("SELECT id FROM work_center WHERE code=%s FOR UPDATE", (code,))
        row = cursor.fetchone()
        if not row:
            raise ApiError('Không tìm thấy tổ máy', 404)
        cursor.execute("UPDATE work_center SET name=%s, minutes_per_day=%s WHERE id=%s", (name[:150], minutes, row['id']))
        audit(cursor, 'WORK_CENTER_UPDATED', entity_type='work_center', entity_id=code, detail=f'Minutes={minutes}')
        return jsonify({'WorkCenterID': code})
    return admin_transaction(work)


@app.route('/api/recipes', methods=['GET'])
@limiter.limit("60 per minute")
def get_recipes():
    def work(cursor):
        cursor.execute("SELECT r.product_id, p.sku AS ProductID, p.name AS ProductName, w.code AS WorkCenterID, "
                       "r.setup_minutes AS SetupMinutes, r.minutes_per_unit AS MinutesPerUnit FROM product_recipe r "
                       "JOIN product p ON p.id=r.product_id JOIN work_center w ON w.id=r.work_center_id ORDER BY p.sku")
        rows = cursor.fetchall()
        for row in rows:
            cursor.execute("SELECT p.sku AS ProductID, b.quantity AS Quantity FROM bom_line b "
                           "JOIN product p ON p.id=b.component_id WHERE b.product_id=%s ORDER BY p.sku",
                           (row.pop('product_id'),))
            row['Items'] = cursor.fetchall()
        return jsonify(json_safe(rows))
    return admin_transaction(work)


@app.route('/api/recipes/<pid>', methods=['PUT'])
@limiter.limit("20 per minute")
def put_recipe(pid):
    def work(cursor):
        data = rfq_body({'WorkCenterID', 'SetupMinutes', 'MinutesPerUnit', 'Items'})
        setup = positive_int(data.get('SetupMinutes') or 0, 'SetupMinutes', 0, 100_000)
        per_unit = positive_int(data.get('MinutesPerUnit'), 'MinutesPerUnit', 1, 100_000)
        items = data.get('Items') or []
        skus = [str(i.get('ProductID') or '') for i in items]
        if not items or len(set(skus)) != len(skus) or pid in skus:
            raise ApiError('Items: cần ít nhất một nguyên liệu, không trùng và không chứa chính thành phẩm', 400)
        product = live_product(cursor, pid)
        parts = [(live_product(cursor, sku), positive_int(i.get('Quantity'), 'Quantity')) for sku, i in zip(skus, items)]
        supply.lock_products(cursor, [product['id'], *[p['id'] for p, _ in parts]])
        if any(p['tracking_mode'] != 'none' for p in [product, *[p for p, _ in parts]]):
            raise ApiError('Chưa hỗ trợ sản phẩm theo dõi lô/serial trong sản xuất', 409)
        cursor.execute("SELECT 1 FROM bom_line WHERE component_id=%s LIMIT 1", (product['id'],))
        if cursor.fetchone():
            raise ApiError('Sản phẩm đang là nguyên liệu của định mức khác (chỉ hỗ trợ một cấp)', 409)
        for part, _ in parts:
            cursor.execute("SELECT 1 FROM product_recipe WHERE product_id=%s", (part['id'],))
            if cursor.fetchone():
                raise ApiError(f"Nguyên liệu {part['sku']} có định mức riêng (chỉ hỗ trợ một cấp)", 409)
        cursor.execute("SELECT id FROM work_center WHERE code=%s", (str(data.get('WorkCenterID') or ''),))
        center = cursor.fetchone()
        if not center:
            raise ApiError('Không tìm thấy tổ máy', 404)
        cursor.execute("DELETE FROM product_recipe WHERE product_id=%s", (product['id'],))
        cursor.execute("INSERT INTO product_recipe (product_id, work_center_id, setup_minutes, minutes_per_unit) "
                       "VALUES (%s,%s,%s,%s)", (product['id'], center['id'], setup, per_unit))
        for part, quantity in parts:
            cursor.execute("INSERT INTO bom_line (product_id, component_id, quantity) VALUES (%s,%s,%s)",
                           (product['id'], part['id'], quantity))
        audit(cursor, 'RECIPE_SAVED', entity_type='product', entity_id=pid[:40], detail=f'{len(parts)} nguyên liệu')
        return jsonify({'ProductID': pid})
    return admin_transaction(work)


@app.route('/api/recipes/<pid>', methods=['DELETE'])
@limiter.limit("20 per minute")
def delete_recipe(pid):
    def work(cursor):
        product = live_product(cursor, pid)
        supply.lock_products(cursor, [product['id']])
        cursor.execute("DELETE FROM product_recipe WHERE product_id=%s", (product['id'],))
        if cursor.rowcount != 1:
            raise ApiError('Sản phẩm chưa có định mức', 404)
        audit(cursor, 'RECIPE_DELETED', entity_type='product', entity_id=pid[:40])
        return jsonify({'message': 'Đã xóa định mức'})
    return admin_transaction(work)


@app.route('/api/ctp', methods=['GET'])
@limiter.limit("60 per minute")
def get_ctp():
    def work(cursor):
        quantity = positive_int(request.args.get('quantity'), 'quantity')
        try:
            requested = optional_date(request.args.get('requested_date'), 'requested_date')
        except ValueError as e:
            raise ApiError(str(e), 400)
        product = live_product(cursor, str(request.args.get('product_id') or '').strip())
        result = production.quote(cursor, product['id'], quantity, date.today())
        result.update({'ProductID': product['sku'], 'AsOf': date.today().isoformat(), 'RequestedDate': requested,
                       'MeetsRequestedDate': None if not requested else
                       bool(result['EarliestDate'] and result['EarliestDate'] <= requested)})
        return jsonify(result)
    return admin_transaction(work)


@app.route('/api/production-orders', methods=['GET'])
@limiter.limit("60 per minute")
def get_production_orders():
    def work(cursor):
        cursor.execute("""
            SELECT o.id, o.code AS ProductionOrderID, p.sku AS ProductID, p.name AS ProductName, o.quantity AS Quantity,
                   o.status AS Status, o.start_date AS StartDate, o.due_date AS DueDate, w.code AS WorkCenterID,
                   s.code AS OrderID, o.close_reason AS CloseReason
            FROM production_order o JOIN product p ON p.id=o.product_id JOIN work_center w ON w.id=o.work_center_id
            LEFT JOIN sales_order s ON s.id=o.sales_order_id
            ORDER BY o.status <> 'Open', o.due_date, o.id LIMIT 200
        """)
        rows = cursor.fetchall()
        for row in rows:
            mo_id = row.pop('id')
            cursor.execute("""
                SELECT p.sku AS ProductID, m.quantity AS Required,
                       COALESCE((SELECT SUM(r.quantity) FROM production_reservation r
                                  WHERE r.production_order_id=m.production_order_id
                                    AND r.component_id=m.component_id), 0) AS Reserved
                FROM production_material m JOIN product p ON p.id=m.component_id
                WHERE m.production_order_id=%s ORDER BY p.sku
            """, (mo_id,))
            row['Materials'] = [{**m, 'Reserved': int(m['Reserved'])} for m in cursor.fetchall()]
            row['MaterialLate'] = row['Status'] == 'Open' and supply.material_late(
                cursor, mo_id, row['StartDate'], date.today())
        return jsonify(json_safe(rows))
    return admin_transaction(work)


@app.route('/api/production-orders', methods=['POST'])
@limiter.limit("20 per minute")
def add_production_order():
    def work(cursor):
        data = rfq_body({'ProductID', 'Quantity', 'OrderID', 'ClientKey'})
        quantity = positive_int(data.get('Quantity'), 'Quantity')
        key = str(data.get('ClientKey') or '') or None
        if key and not re.fullmatch(r'[A-Za-z0-9-]{1,40}', key):
            raise ApiError('ClientKey không hợp lệ', 400)
        product = live_product(cursor, str(data.get('ProductID') or ''))
        plan = production.recipe(cursor, product['id'])
        supply.lock_products(cursor, [product['id'], *[i['component_id'] for i in (plan or {}).get('items', [])]])
        if key:
            cursor.execute("SELECT code, product_id, quantity, due_date FROM production_order WHERE client_key=%s", (key,))
            seen = cursor.fetchone()
            if seen:
                if (seen['product_id'], seen['quantity']) != (product['id'], quantity):
                    raise ApiError('ClientKey đã dùng cho lệnh khác', 409)
                return jsonify(json_safe({'ProductionOrderID': seen['code'], 'DueDate': seen['due_date']}))
        sales_order = None
        if data.get('OrderID'):
            cursor.execute("SELECT o.id FROM sales_order o JOIN sales_order_item i ON i.order_id=o.id "
                           "WHERE o.code=%s AND i.product_id=%s AND o.status IN ('Pending','Accepted','Processing') "
                           "LIMIT 1", (str(data['OrderID']), product['id']))
            found = cursor.fetchone()
            if not found:
                raise ApiError('Đơn hàng không tồn tại, đã đóng hoặc không có sản phẩm này', 400)
            sales_order = found['id']
        code = next_code(cursor, 'MO', 'MO')
        user_id = user_id_by_username(cursor, current_identity())
        _, due = production.create(cursor, product['id'], quantity, code, user_id, sales_order, key, date.today())
        supply.recompute(cursor, [product['id'], *[i['component_id'] for i in plan['items']]],
                         f'Tạo lệnh sản xuất {code}', user_id)
        audit(cursor, 'PRODUCTION_CREATED', entity_type='production_order', entity_id=code, to_status='Open')
        return jsonify(json_safe({'ProductionOrderID': code, 'DueDate': due})), 201
    return admin_transaction(work)


def _locked_production(cursor, code):
    order, products = production.open_order(cursor, code)
    supply.lock_products(cursor, products)
    return order, products, user_id_by_username(cursor, current_identity())


@app.route('/api/production-orders/<code>/complete', methods=['POST'])
@limiter.limit("20 per minute")
def complete_production_order(code):
    def work(cursor):
        order, products, user_id = _locked_production(cursor, code)
        if order['wh_deleted'] or order['wh_status'] != 'Active':
            raise ApiError('Kho của tổ máy đã ngừng hoạt động', 409)
        if production.reserve_materials(cursor, order['id'], date.today()):
            raise ApiError('Chưa đủ nguyên liệu trong kho để hoàn thành lệnh', 409)
        held = production.reservations(cursor, order['id'])
        production.close(cursor, order, 'Completed', None)
        for row in held:
            production.release(cursor, row)
            stock_change(cursor, row['component_id'], row['warehouse_id'], -int(row['quantity']), 'ProductionIssue',
                         'ProductionOrder', order['id'], code, user_id)
        stock_change(cursor, order['product_id'], order['warehouse_id'], int(order['quantity']), 'ProductionReceipt',
                     'ProductionOrder', order['id'], code, user_id)
        supply.recompute(cursor, products, f'Hoàn thành lệnh sản xuất {code}', user_id)
        audit(cursor, 'PRODUCTION_COMPLETED', entity_type='production_order', entity_id=code,
              from_status='Open', to_status='Completed')
        return jsonify({'message': 'Đã hoàn thành', 'Status': 'Completed'})
    return admin_transaction(work)


@app.route('/api/production-orders/<code>/cancel', methods=['POST'])
@limiter.limit("20 per minute")
def cancel_production_order(code):
    def work(cursor):
        reason = required_reason(rfq_body({'Reason'}))
        order, products, user_id = _locked_production(cursor, code)
        held = production.reservations(cursor, order['id'])
        production.close(cursor, order, 'Cancelled', reason)
        for row in held:
            production.release(cursor, row)
        supply.recompute(cursor, products, f'Hủy lệnh sản xuất {code}', user_id)
        audit(cursor, 'PRODUCTION_CANCELLED', entity_type='production_order', entity_id=code,
              from_status='Open', to_status='Cancelled', detail=reason)
        return jsonify({'message': 'Đã hủy', 'Status': 'Cancelled'})
    return admin_transaction(work)


@app.route('/api/production-orders/<code>/reschedule', methods=['POST'])
@limiter.limit("20 per minute")
def reschedule_production_order(code):
    def work(cursor):
        order, products, user_id = _locked_production(cursor, code)
        due = production.reschedule(cursor, order, date.today())
        supply.recompute(cursor, products, f'Xếp lại lịch {code}', user_id)
        audit(cursor, 'PRODUCTION_RESCHEDULED', entity_type='production_order', entity_id=code, detail=f'Due={due}')
        return jsonify(json_safe({'ProductionOrderID': code, 'DueDate': due}))
    return admin_transaction(work)


# ══════════════════════════════════════════════════════
#  Phase 3.4: vị trí trong kho (bin)
# ══════════════════════════════════════════════════════

LOCATION_CODE = re.compile(r'[A-Za-z0-9._-]{1,20}')
LOCATION_ATTRS = ('Zone', 'Aisle', 'Rack', 'Shelf')


def live_warehouse(cursor, wid):
    cursor.execute("SELECT id FROM warehouse WHERE code=%s AND deleted_at IS NULL", (wid,))
    row = cursor.fetchone()
    if not row:
        raise ApiError('Không tìm thấy kho hàng', 404)
    return row['id']


def location_row(cursor, warehouse_pk, code):
    cursor.execute("SELECT id, code, status FROM warehouse_location WHERE warehouse_id=%s AND code=%s FOR UPDATE",
                   (warehouse_pk, str(code or '').strip()))
    row = cursor.fetchone()
    if not row:
        raise ApiError(f'Không tìm thấy vị trí {code}', 404)
    return row


def location_attr(data, name):
    return str(data.get(name) or '').strip()[:20] or None


@app.route('/api/warehouses/<wid>/locations', methods=['GET'])
@limiter.limit("60 per minute")
def get_locations(wid):
    def work(cursor):
        warehouse_pk = live_warehouse(cursor, wid)
        bins.default_location(cursor, warehouse_pk)
        cursor.execute("""
            SELECT id, code, zone, aisle, rack, shelf, status FROM warehouse_location
            WHERE warehouse_id=%s ORDER BY code <> 'DEFAULT', code
        """, (warehouse_pk,))
        locations = cursor.fetchall()
        cursor.execute("""
            SELECT d.location_id, p.sku, p.name, d.quantity, t.code AS lot, t.expiry_date
            FROM stock_detail d JOIN product p ON p.id = d.product_id LEFT JOIN lot t ON t.id = d.lot_id
            WHERE d.warehouse_id=%s ORDER BY p.sku, t.expiry_date, t.code
        """, (warehouse_pk,))
        stock = cursor.fetchall()
        return jsonify([{
            'Code': l['code'], 'Zone': l['zone'], 'Aisle': l['aisle'], 'Rack': l['rack'], 'Shelf': l['shelf'],
            'Status': l['status'],
            'Stock': [{'ProductID': s['sku'], 'ProductName': s['name'], 'Quantity': int(s['quantity']),
                       'LotCode': s['lot'], 'ExpiryDate': s['expiry_date'].isoformat() if s['expiry_date'] else None}
                      for s in stock if s['location_id'] == l['id']],
        } for l in locations])
    return admin_transaction(work)


@app.route('/api/warehouses/<wid>/locations', methods=['POST'])
@limiter.limit("30 per minute")
def create_location(wid):
    def work(cursor):
        data = rfq_body({'Code', *LOCATION_ATTRS})
        warehouse_pk = live_warehouse(cursor, wid)
        code = str(data.get('Code') or '').strip().upper()
        if not LOCATION_CODE.fullmatch(code):
            raise ApiError('Code gồm 1-20 ký tự chữ, số, ".", "_" hoặc "-"', 400)
        bins.default_location(cursor, warehouse_pk)        # DEFAULT luôn là mã dành riêng
        try:
            cursor.execute("INSERT INTO warehouse_location (warehouse_id, code, zone, aisle, rack, shelf) "
                           "VALUES (%s, %s, %s, %s, %s, %s)",
                           (warehouse_pk, code, *(location_attr(data, a) for a in LOCATION_ATTRS)))
        except IntegrityError as e:
            if e.errno != errorcode.ER_DUP_ENTRY:
                raise
            raise ApiError(f'Vị trí {code} đã có trong kho này', 409)
        audit(cursor, 'LOCATION_CREATED', entity_type='warehouse', entity_id=str(wid)[:40], detail=f'Location={code}')
        return jsonify({'message': 'Đã thêm vị trí', 'Code': code}), 201
    return admin_transaction(work)


@app.route('/api/warehouses/<wid>/locations/<code>', methods=['PATCH'])
@limiter.limit("30 per minute")
def update_location(wid, code):
    def work(cursor):
        data = rfq_body({'Status', *LOCATION_ATTRS})
        warehouse_pk = live_warehouse(cursor, wid)
        location = location_row(cursor, warehouse_pk, code)
        status = data.get('Status', location['status'])
        if status not in ('Active', 'Inactive'):
            raise ApiError('Status phải là Active hoặc Inactive', 400)
        if status == 'Inactive':
            if location['code'] == bins.DEFAULT_CODE:
                raise ApiError('Không tắt được vị trí DEFAULT', 409)
            cursor.execute("SELECT 1 FROM stock_detail WHERE location_id=%s LIMIT 1 FOR UPDATE", (location['id'],))
            if cursor.fetchone():
                raise ApiError('Vị trí còn hàng: chuyển hết sang vị trí khác trước', 409)
        cursor.execute("UPDATE warehouse_location SET status=%s WHERE id=%s", (status, location['id']))
        for attr in LOCATION_ATTRS:
            if attr in data:
                cursor.execute(f"UPDATE warehouse_location SET {attr.lower()}=%s WHERE id=%s",
                               (location_attr(data, attr), location['id']))
        audit(cursor, 'LOCATION_UPDATED', entity_type='warehouse', entity_id=str(wid)[:40],
              detail=f'Location={location["code"]} Status={status}')
        return jsonify({'message': 'Đã cập nhật vị trí'})
    return admin_transaction(work)


@app.route('/api/warehouses/<wid>/transfers', methods=['POST'])
@limiter.limit("30 per minute")
def create_bin_transfer(wid):
    """Chuyển hàng giữa hai vị trí trong cùng kho: tổng tồn và phần giữ không đổi."""
    def work(cursor):
        data = rfq_body({'ProductID', 'FromLocation', 'ToLocation', 'Quantity', 'RequestKey', 'Note', 'LotCode'})
        warehouse_pk = live_warehouse(cursor, wid)
        key = str(data.get('RequestKey') or '').strip()
        if not key or len(key) > 64:
            raise ApiError('Cần RequestKey (tối đa 64 ký tự) để chống gửi lặp', 400)
        try:
            quantity = parse_int(data.get('Quantity'))
        except (TypeError, ValueError):
            raise ApiError('Quantity không hợp lệ', 400)
        if quantity < 1:
            raise ApiError('Quantity phải lớn hơn 0', 400)
        product_pk = id_of(cursor, 'product', str(data.get('ProductID') or '').strip())
        if not product_pk:
            raise ApiError('Sản phẩm không tồn tại', 400)
        source = location_row(cursor, warehouse_pk, data.get('FromLocation'))
        target = location_row(cursor, warehouse_pk, data.get('ToLocation'))
        if source['id'] == target['id']:
            raise ApiError('Vị trí nguồn và đích phải khác nhau', 400)
        lot_pk = bins.NO_LOT
        if bins.tracking_mode(cursor, product_pk) != 'none':
            lot_pk = lot_of(cursor, product_pk, data.get('LotCode'))['id']

        # Khóa số dư trước: mọi thay đổi chi tiết của (kho, sản phẩm) đều xếp hàng ở đây.
        cursor.execute("SELECT on_hand FROM stock_balance WHERE warehouse_id=%s AND product_id=%s FOR UPDATE",
                       (warehouse_pk, product_pk))
        balance_row = cursor.fetchone()
        cursor.execute("SELECT id, warehouse_id, product_id, from_location_id, to_location_id, quantity, lot_id "
                       "FROM bin_transfer WHERE request_key=%s FOR UPDATE", (key,))
        done = cursor.fetchone()
        wanted = (warehouse_pk, product_pk, source['id'], target['id'], quantity)
        if done:
            if wanted != tuple(done[c] for c in ('warehouse_id', 'product_id', 'from_location_id',
                                                  'to_location_id', 'quantity')) or done['lot_id'] != lot_pk:
                raise ApiError('RequestKey đã dùng cho một lần chuyển khác', 409)
            return jsonify({'message': 'Đã chuyển trước đó', 'TransferID': done['id']})
        if target['status'] != 'Active':
            raise ApiError('Vị trí đích đã tắt', 409)
        here = bins.held_at(cursor, warehouse_pk, product_pk, source['id'], lot_pk)
        if not balance_row or quantity > here:
            raise ApiError(f'Vị trí {source["code"]} chỉ còn {here}', 409)

        user_id = user_id_by_username(cursor, current_identity())
        note = str(data.get('Note') or '').strip()[:255] or None
        cursor.execute("INSERT INTO bin_transfer (request_key, warehouse_id, product_id, from_location_id, "
                       "to_location_id, quantity, note, created_by_user_id, lot_id) "
                       "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", (key, *wanted, note, user_id, lot_pk))
        transfer_pk = cursor.lastrowid
        on_hand = int(balance_row['on_hand'])
        label = f'{source["code"]} -> {target["code"]}'
        for delta, after in ((-quantity, on_hand - quantity), (quantity, on_hand)):
            cursor.execute("""
                INSERT INTO stock_movement (movement_type, warehouse_id, product_id, quantity_delta, quantity_after,
                                            reference_type, reference_id, note, created_by_user_id)
                VALUES ('BinTransfer', %s, %s, %s, %s, 'BinTransfer', %s, %s, %s)
            """, (warehouse_pk, product_pk, delta, after, transfer_pk, label, user_id))
            movement_pk = cursor.lastrowid
            if delta < 0:
                bins.take(cursor, warehouse_pk, product_pk, source['id'], quantity, movement_pk, lot_pk)
            else:
                bins.put(cursor, warehouse_pk, product_pk, target['id'], quantity, movement_pk, lot_pk)
        audit(cursor, 'BIN_TRANSFER', entity_type='warehouse', entity_id=str(wid)[:40],
              detail=f'Product={data.get("ProductID")} Qty={quantity} {label}')
        return jsonify({'message': 'Đã chuyển vị trí', 'TransferID': transfer_pk}), 201
    try:
        return admin_transaction(work)
    except IntegrityError as e:          # hai yêu cầu cùng RequestKey nhưng khác sản phẩm, cùng lúc
        if e.errno != errorcode.ER_DUP_ENTRY:
            raise
        return jsonify({'error': 'RequestKey đã dùng cho một lần chuyển khác', 'code': 409}), 409


def lot_of(cursor, product_pk, code):
    code = str(code or '').strip()
    if not code:
        raise ApiError('Sản phẩm theo dõi lô/serial: cần chọn LotCode', 400)
    cursor.execute("SELECT id, code FROM lot WHERE product_id=%s AND code=%s", (product_pk, code))
    row = cursor.fetchone()
    if not row:
        raise ApiError(f'Không tìm thấy lô {code}', 404)
    return row


@app.route('/api/products/<pid>/tracking', methods=['PATCH'])
@limiter.limit("20 per minute")
def set_product_tracking(pid):
    """Bật/tắt theo dõi lô, serial. Chỉ đổi khi không còn tồn để không có hàng "không rõ lô"."""
    def work(cursor):
        data = rfq_body({'Mode', 'HasExpiry'})
        mode = str(data.get('Mode') or '')
        if mode not in ('none', 'lot', 'serial'):
            raise ApiError('Mode phải là none, lot hoặc serial', 400)
        has_expiry = 1 if mode != 'none' and data.get('HasExpiry') is True else 0
        product_pk = id_of(cursor, 'product', pid)
        if not product_pk:
            raise ApiError('Không tìm thấy sản phẩm', 404)
        supply.lock_products(cursor, [product_pk])
        if mode != 'none':
            cursor.execute("SELECT 1 FROM product_recipe WHERE product_id=%s UNION ALL "
                           "SELECT 1 FROM bom_line WHERE component_id=%s LIMIT 1", (product_pk, product_pk))
            if cursor.fetchone():
                raise ApiError('Sản phẩm đang nằm trong định mức sản xuất: chưa hỗ trợ lô/serial', 409)
        cursor.execute("SELECT on_hand FROM stock_balance WHERE product_id=%s FOR UPDATE", (product_pk,))
        if any(int(r['on_hand']) for r in cursor.fetchall()):
            raise ApiError('Chỉ đổi cách theo dõi khi sản phẩm không còn tồn kho', 409)
        cursor.execute("UPDATE product SET tracking_mode=%s, has_expiry=%s WHERE id=%s", (mode, has_expiry, product_pk))
        audit(cursor, 'PRODUCT_TRACKING', entity_type='product', entity_id=str(pid)[:40],
              detail=f'Mode={mode} HasExpiry={has_expiry}')
        return jsonify({'message': 'Đã đổi cách theo dõi', 'TrackingMode': mode, 'HasExpiry': bool(has_expiry)})
    return admin_transaction(work)


@app.route('/api/lots', methods=['GET'])
@limiter.limit("60 per minute")
def get_lots():
    """Tồn theo lô/serial, hạn gần nhất trước. Status: Expired / Expiring (30 ngày) / OK."""
    def work(cursor):
        sku = str(request.args.get('ProductID') or '').strip()
        cursor.execute("""
            SELECT p.sku AS ProductID, p.name AS ProductName, p.tracking_mode AS TrackingMode, t.code AS LotCode,
                   t.expiry_date, w.code AS WarehouseID, SUM(d.quantity) AS Quantity
            FROM stock_detail d JOIN lot t ON t.id = d.lot_id JOIN product p ON p.id = d.product_id
            JOIN warehouse w ON w.id = d.warehouse_id
            WHERE (%s = '' OR p.sku = %s)
            GROUP BY p.sku, p.name, p.tracking_mode, t.code, t.expiry_date, w.code
            ORDER BY t.expiry_date IS NULL, t.expiry_date, p.sku, t.code, w.code
        """, (sku, sku))
        today = date.today()
        rows = cursor.fetchall()
        for row in rows:
            expiry = row.pop('expiry_date')
            row['ExpiryDate'] = expiry.isoformat() if expiry else None
            row['Quantity'] = int(row['Quantity'])
            row['Status'] = ('OK' if not expiry or expiry > today + timedelta(days=30)
                             else 'Expired' if expiry < today else 'Expiring')
        return jsonify(rows)
    return admin_transaction(work)


@app.route('/api/lots/trace', methods=['GET'])
@limiter.limit("60 per minute")
def trace_lot():
    """Lịch sử một lô/serial: vào từ phiếu nào, ra cho đơn nào (bỏ qua chuyển vị trí)."""
    def work(cursor):
        product_pk = id_of(cursor, 'product', str(request.args.get('ProductID') or '').strip())
        if not product_pk:
            raise ApiError('Sản phẩm không tồn tại', 404)
        lot = lot_of(cursor, product_pk, request.args.get('LotCode'))
        cursor.execute(f"""
            SELECT m.id, m.movement_type AS Type, {MOVEMENT_REF_CODE} AS Reference, so.code AS OrderID,
                   w.code AS WarehouseID, bm.quantity_delta AS Quantity, m.created_at AS At
            {MOVEMENT_FROM}
            JOIN bin_movement bm ON bm.movement_id = m.id
            LEFT JOIN sales_return sr ON m.reference_type = 'SalesReturn' AND sr.id = m.reference_id
            LEFT JOIN sales_order so ON so.id = COALESCE(rs.order_id, sr.order_id,
                      CASE WHEN m.reference_type = 'SalesOrder' THEN m.reference_id END)
            WHERE bm.lot_id=%s AND m.movement_type <> 'BinTransfer' ORDER BY m.id
        """, (lot['id'],))
        moves = {}
        for row in cursor.fetchall():
            entry = moves.get(row['id'])
            if entry:
                entry['Quantity'] += int(row['Quantity'])
            else:
                moves[row.pop('id')] = {**row, 'Quantity': int(row['Quantity'])}
        return jsonify(json_safe(list(moves.values())))
    return admin_transaction(work)


@app.route('/api/lots/write-off', methods=['POST'])
@limiter.limit("20 per minute")
def write_off_lot():
    """Hủy hàng theo đúng lô/serial (hết hạn, hỏng, mất): ghi ManualAdjustment âm."""
    def work(cursor):
        data = rfq_body({'ProductID', 'WarehouseID', 'LotCode', 'Quantity', 'Reason'})
        warehouse_pk = live_warehouse(cursor, str(data.get('WarehouseID') or ''))
        product_pk = id_of(cursor, 'product', str(data.get('ProductID') or '').strip())
        if not product_pk:
            raise ApiError('Sản phẩm không tồn tại', 404)
        reason = required_reason(data)
        try:
            quantity = parse_int(data.get('Quantity'))
        except (TypeError, ValueError):
            raise ApiError('Quantity không hợp lệ', 400)
        if quantity < 1:
            raise ApiError('Quantity phải lớn hơn 0', 400)
        supply.lock_products(cursor, [product_pk])
        lot = lot_of(cursor, product_pk, data.get('LotCode'))
        user_id = user_id_by_username(cursor, current_identity())
        try:
            result = stock_change(cursor, product_pk, warehouse_pk, -quantity, 'ManualAdjustment',
                                  note=f'Hủy lô {lot["code"]}: {reason}', user_id=user_id, lots=[(lot['id'], quantity)])
        except ValueError as e:
            raise ApiError(str(e), 409)
        supply.recompute(cursor, [product_pk], f'Hủy hàng lô {lot["code"]}', user_id)
        audit(cursor, 'LOT_WRITE_OFF', entity_type='product', entity_id=str(data.get('ProductID'))[:40],
              detail=f'Lot={lot["code"]} Qty={quantity} Reason={reason}')
        return jsonify({'message': 'Đã hủy hàng', 'AdjustmentID': result['MovementID']}), 201
    return admin_transaction(work)


def promise_view(cursor, order, oid, detailed):
    """Trạng thái lời hứa của đơn. Khách chỉ thấy ngày của đơn mình, không thấy nguồn/lý do nội bộ."""
    today = date.today()
    requested = order['requested_date']
    plans = {}
    lines = []
    for line in supply.order_lines(cursor, order['id']):
        cursor.execute("""
            SELECT p.revision, p.product_id, p.quantity, p.promised_date, p.from_stock, p.from_po, p.sources,
                   p.reason, u.username AS created_by, p.created_at
            FROM order_promise p LEFT JOIN app_user u ON u.id = p.created_by_user_id
            WHERE p.order_item_id=%s ORDER BY p.revision
        """, (line['id'],))
        history = cursor.fetchall()
        last = history[-1] if history else None
        promised = last['promised_date'] if last else None
        current = None
        if order['status'] in ('Cancelled', 'Rejected'):
            state = 'Void'
        elif not last:
            state = 'NotPromised'
        elif order['status'] == 'Completed':
            state = 'Fulfilled'
        elif order['status'] in ('Accepted', 'Processing'):
            state = 'Reserved'
        else:
            if line['product_id'] not in plans:
                plans[line['product_id']] = supply.current_plan(cursor, line['product_id'], today)
            entry = plans[line['product_id']].get(line['id'])
            current = entry[2]['date'] if entry else None
            changed = last['product_id'] != line['product_id'] or last['quantity'] != line['quantity']
            if changed or (promised and (not current or current > max(promised, today))):
                state = 'NeedsReconfirmation'
            else:
                state = 'Confirmed' if promised else 'NotDetermined'
        shown = promised if state in ('Confirmed', 'Reserved', 'Fulfilled') else None
        item = {'LineID': line['id'], 'LineNo': line['line_no'], 'ProductID': line['sku'],
                'Quantity': line['quantity'], 'Status': state, 'PromisedDate': shown,
                'LastPromisedDate': promised, 'PromisedAt': last['created_at'] if last else None,
                'Late': None if not (shown and requested) else shown > requested}
        if detailed:
            item['CurrentEarliestDate'] = current
            item['Revisions'] = [{
                'Revision': h['revision'], 'Quantity': h['quantity'], 'PromisedDate': h['promised_date'],
                'FromStock': h['from_stock'], 'FromPurchaseOrders': h['from_po'],
                'Sources': supply.load_sources(h['sources']), 'Reason': h['reason'],
                'CreatedBy': h['created_by'], 'CreatedAt': h['created_at']} for h in history]
        lines.append(item)
    return json_safe({'OrderID': oid, 'OrderStatus': order['status'], 'RequestedDate': requested,
                      'PromisedDate': later_of(l['PromisedDate'] for l in lines), 'Lines': lines})


@app.route('/api/orders/<oid>/promise', methods=['GET'])
@limiter.limit("60 per minute")
def get_order_promise(oid):
    claims = get_jwt()
    role = claims.get('role')
    if role not in ('admin',) + ORG_ALL_ROLES:
        return jsonify({'error': 'Forbidden: Không có quyền xem đơn hàng', 'code': 403}), 403
    code = None
    if role != 'admin':
        code = claims_customer_code(claims) or ''

    def work(cursor):
        order = find_order(cursor, oid, code)
        return jsonify(promise_view(cursor, order, oid, role == 'admin'))

    return run_transaction(work)


@app.route('/api/orders/<oid>/promise', methods=['POST'])
@limiter.limit("20 per minute")
def create_order_promise(oid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'Reason'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    reason = str(clean.get('Reason') or '').strip()[:255] or 'Xác nhận ngày giao'

    def work(cursor):
        order, lines = pending_order_lines(cursor, oid)
        user_id = user_id_by_username(cursor, current_identity())
        supply.promise_lines(cursor, lines, reason, user_id)
        supply.recompute(cursor, [l['product_id'] for l in lines], f'Đơn {oid} được hứa giao', user_id)
        audit(cursor, 'ORDER_PROMISED', entity_type='order', entity_id=oid, detail=reason)
        return jsonify(promise_view(cursor, order, oid, True)), 201

    return run_transaction(work)


@app.route('/api/promises/recompute', methods=['POST'])
@limiter.limit("10 per minute")
def recompute_promises():
    """Dùng khi số liệu đổi mà không có sự kiện nào (ví dụ PO vừa quá hạn)."""
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'ProductID', 'Reason'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400

    def work(cursor):
        sku = str(clean.get('ProductID') or '').strip()
        if sku:
            product_pk = id_of(cursor, 'product', sku)
            if not product_pk:
                raise ApiError('Sản phẩm không tồn tại', 404)
            product_ids = [product_pk]
        else:
            cursor.execute("""
                SELECT DISTINCT i.product_id FROM order_promise p
                JOIN sales_order_item i ON i.id = p.order_item_id
                JOIN sales_order o ON o.id = i.order_id WHERE o.status='Pending'
            """)
            product_ids = [r['product_id'] for r in cursor.fetchall()]
        supply.lock_products(cursor, product_ids)
        changed = supply.recompute(cursor, product_ids, str(clean.get('Reason') or 'Tính lại lời hứa'),
                                   user_id_by_username(cursor, current_identity()))
        return jsonify({'AffectedPromises': changed})

    return run_transaction(work)


@app.route('/api/orders/<oid>/shortage-pr', methods=['POST'])
@limiter.limit("20 per minute")
def create_shortage_requisition(oid):
    """PR đúng số còn thiếu của đơn Pending, liên kết dòng đơn; bấm lại không sinh trùng."""
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'WarehouseID'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    warehouse_code = str(clean.get('WarehouseID') or '').strip()

    def work(cursor):
        warehouse_pk = None
        if warehouse_code:
            warehouse_pk = id_of(cursor, 'warehouse', warehouse_code)
            if not warehouse_pk:
                raise ApiError('Kho không tồn tại', 400)
        order, lines = pending_order_lines(cursor, oid)
        today = date.today()
        user_id = user_id_by_username(cursor, current_identity())

        def shortages():
            return [supply.atp(cursor, l['product_id'], l['quantity'], today, l['id'])['Shortage'] for l in lines]

        # Đơn đang mua bù thì giữ chỗ ưu tiên (bản chụp lời hứa), nếu không hai đơn cùng tính một lượng tồn
        if any(shortages()):
            supply.promise_lines(cursor, lines, 'Lập yêu cầu mua cho phần thiếu', user_id)
            supply.recompute(cursor, [l['product_id'] for l in lines], f'Đơn {oid} lập yêu cầu mua', user_id)
        report, to_buy = [], []
        for line, shortage in zip(lines, shortages()):
            requested, refs = supply.pending_pr_quantity(cursor, line['id'], line['product_id'], today)
            quantity = max(0, shortage - requested)
            report.append({'LineNo': line['line_no'], 'ProductID': line['sku'], 'Shortage': shortage,
                           'AlreadyRequested': requested, 'ExistingPRIDs': refs, 'NewQuantity': quantity})
            if quantity:
                to_buy.append((line, quantity))
        if not to_buy:
            message = ('Đơn không thiếu hàng' if not any(r['Shortage'] for r in report)
                       else 'Phần thiếu đã có yêu cầu mua, không tạo thêm')
            return jsonify({'message': message, 'PRID': None, 'Lines': report})
        prid = next_code(cursor, 'PR', 'PR')
        cursor.execute("""
            INSERT INTO purchase_requisition (code, warehouse_id, requested_by_user_id, status, reason)
            VALUES (%s, %s, %s, 'Pending_Approval', %s)
        """, (prid, warehouse_pk, user_id, f'Thiếu hàng cho đơn {oid}'))
        pr_pk = cursor.lastrowid
        for line_no, (line, quantity) in enumerate(to_buy, start=1):
            cursor.execute("INSERT INTO purchase_requisition_item (pr_id, line_no, product_id, quantity) "
                           "VALUES (%s, %s, %s, %s)", (pr_pk, line_no, line['product_id'], quantity))
            cursor.execute("INSERT INTO purchase_requisition_source (pr_item_id, order_item_id, quantity) "
                           "VALUES (%s, %s, %s)", (cursor.lastrowid, line['id'], quantity))
        approvals.submit(cursor, 'PR', pr_pk, user_id)
        audit(cursor, 'PR_CREATED', entity_type='pr', entity_id=prid, detail=f'Shortage of order {oid}')
        return jsonify({'message': 'Đã tạo yêu cầu mua cho phần thiếu', 'PRID': prid, 'Lines': report}), 201

    return run_transaction(work)


# ══════════════════════════════════════════════════════
#  RETURN ORDERS  (sales_return + sales_return_item; API vẫn phẳng: 1 sản phẩm / yêu cầu)
# ══════════════════════════════════════════════════════

RETURN_SELECT = """
    SELECT r.code AS ReturnID, o.code AS OriginalOrderID, p.sku AS ProductID, ri.quantity AS Quantity,
           r.reason AS Reason, r.status AS Status, ri.refund_amount AS RefundAmount,
           CASE WHEN r.status = 'Rejected' THEN 'Rejected'
                WHEN r.refund_status = 'Refunded' THEN 'Pending'
                ELSE r.refund_status END AS RefundStatus,
           rv.username AS ReviewedBy, r.reviewed_at AS ReviewedAt, r.received_at AS ReceivedAt,
           r.created_at AS CreatedAt, r.created_by_user_id AS CreatedByUserID,
           IF(cu.customer_type = 'Business', cu.code, NULL) AS OrganizationID,
           cu.code AS CustomerID, cu.name AS CustomerName, p.name AS ProductName, u.code AS Unit
    FROM sales_return r
    JOIN sales_order o ON o.id = r.order_id
    JOIN customer cu ON cu.id = o.customer_id
    JOIN sales_return_item ri ON ri.return_id = r.id
    JOIN sales_order_item oi ON oi.id = ri.order_item_id
    JOIN product p ON p.id = oi.product_id
    JOIN unit_of_measure u ON u.id = p.uom_id
    LEFT JOIN app_user rv ON rv.id = r.reviewed_by_user_id
"""


@app.route('/api/returns', methods=['GET'])
@limiter.limit("30 per minute")
def get_returns():
    claims = get_jwt()
    role = claims.get('role')
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    order_by = " ORDER BY r.created_at DESC, r.id DESC"
    if role == 'admin':
        cursor.execute(RETURN_SELECT + order_by)
    else:
        cursor.execute(RETURN_SELECT + " WHERE cu.code=%s" + order_by, (claims_customer_code(claims),))
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))

@app.route('/api/returns', methods=['POST'])
@limiter.limit("10 per minute")
def add_return_order():
    claims = get_jwt()
    role = claims.get('role')
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, RETURN_ALLOWED_CREATE | {'ProductID'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    order_code = str(clean.get('OriginalOrderID') or '').strip()
    reason = str(clean.get('Reason') or '').strip()
    sku = str(clean.get('ProductID') or '').strip() or None
    if not order_code or not reason:
        return jsonify({'error': 'Thiếu OriginalOrderID hoặc Reason', 'code': 400}), 400
    if len(reason) > 255:
        return jsonify({'error': 'Lý do trả hàng tối đa 255 ký tự', 'code': 400}), 400
    try:
        quantity = parse_int(clean.get('Quantity'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Số lượng trả hàng không hợp lệ', 'code': 400}), 400
    if quantity < 1:
        return jsonify({'error': 'Số lượng trả hàng phải lớn hơn 0', 'code': 400}), 400
    if role not in ('admin', 'customer') + ORG_ROLES:
        return jsonify({'error': 'Forbidden: Không có quyền tạo yêu cầu trả hàng', 'code': 403}), 403

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT o.id, o.status AS Status, cu.code AS CustomerCode
            FROM sales_order o JOIN customer cu ON cu.id = o.customer_id WHERE o.code=%s FOR UPDATE
        """, (order_code,))
        order = cursor.fetchone()
        if not order:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy đơn hàng gốc', 'code': 404}), 404
        if role != 'admin':
            mine = claims_customer_code(claims)
            if not mine or order['CustomerCode'] != mine:
                conn.rollback()
                return jsonify({'error': 'Forbidden: Không có quyền trả đơn hàng này', 'code': 403}), 403
        # Chỉ trả hàng khi đã giao xong (Completed). Đơn Accepted/Processing chưa tới tay
        # khách: nếu không muốn nhận thì HỦY đơn (hoàn kho), không phải "trả hàng".
        if order['Status'] != 'Completed':
            conn.rollback()
            return jsonify({'error': 'Chỉ có thể yêu cầu trả hàng cho đơn đã hoàn tất (Completed). Đơn chưa giao hãy dùng chức năng hủy đơn.', 'code': 409}), 409

        cursor.execute("""
            SELECT i.id, i.quantity, p.sku FROM sales_order_item i JOIN product p ON p.id = i.product_id
            WHERE i.order_id=%s ORDER BY i.line_no FOR UPDATE
        """, (order['id'],))
        order_items = cursor.fetchall()
        if sku:
            order_items = [i for i in order_items if i['sku'] == sku]
        if not order_items:
            conn.rollback()
            return jsonify({'error': 'Sản phẩm không thuộc đơn hàng', 'code': 400}), 400
        if len(order_items) > 1:
            conn.rollback()
            return jsonify({'error': 'Đơn có nhiều dòng hàng: cần chỉ rõ ProductID cần trả', 'code': 400}), 400
        item = order_items[0]
        cursor.execute("SELECT 1 FROM sales_order_closure WHERE order_id=%s", (order['id'],))
        if cursor.fetchone():
            cursor.execute("SELECT shipped_qty FROM v_so_item_fulfilment WHERE order_item_id=%s", (item['id'],))
            item['quantity'] = int(cursor.fetchone()['shipped_qty'])
        if quantity > int(item['quantity']):
            conn.rollback()
            return jsonify({'error': f'Số lượng trả vượt quá số lượng đơn ({item["quantity"]})', 'code': 400}), 400

        cursor.execute("""
            SELECT COALESCE(SUM(ri.quantity), 0) AS used
            FROM sales_return_item ri JOIN sales_return r ON r.id = ri.return_id
            WHERE ri.order_item_id=%s AND r.status IN ('Pending','Approved','Received')
        """, (item['id'],))
        used = int(cursor.fetchone()['used'])
        if used + quantity > int(item['quantity']):
            conn.rollback()
            return jsonify({'error': f'Đã có {used} sản phẩm được yêu cầu trả cho đơn này', 'code': 409}), 409

        return_code = next_code(cursor, 'RTN', 'RTN')
        cursor.execute("""
            INSERT INTO sales_return (code, order_id, status, refund_status, reason, created_by_user_id)
            VALUES (%s, %s, 'Pending', 'None', %s, %s)
        """, (return_code, order['id'], reason, user_id_by_username(cursor, claims.get('sub'))))
        cursor.execute("""
            INSERT INTO sales_return_item (return_id, order_id, order_item_id, quantity, refund_amount)
            VALUES (%s, %s, %s, %s, 0)
        """, (cursor.lastrowid, order['id'], item['id'], quantity))
        audit(cursor, 'RETURN_CREATED', entity_type='return', entity_id=return_code, to_status='Pending',
              detail=f'Order={order_code} Qty={quantity}')
        conn.commit()
        return jsonify({'message': 'Đã tạo yêu cầu trả hàng', 'ReturnID': return_code}), 201
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/api/returns/<rid>/status', methods=['PATCH'])
@limiter.limit("20 per minute")
def update_return_status(rid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    extra_fields = set(d.keys()) - {'Status'}
    if extra_fields:
        return jsonify({'error': f'Phát hiện trường không được phép (Mass Assignment): {", ".join(sorted(extra_fields))}', 'code': 400}), 400
    new_status = d.get('Status')
    if new_status not in ('Approved', 'Rejected'):
        return jsonify({'error': 'Trạng thái không hợp lệ (Approved/Rejected)', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT r.id, r.order_id, r.status, r.created_by_user_id, o.code AS OrderCode
            FROM sales_return r JOIN sales_order o ON o.id = r.order_id WHERE r.code=%s FOR UPDATE
        """, (rid,))
        ret = cursor.fetchone()
        if not ret:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy yêu cầu trả hàng', 'code': 404}), 404
        if ret['status'] != 'Pending':
            if ret['status'] == new_status:
                conn.commit()
                return jsonify({'message': f'Yêu cầu trả hàng đã ở trạng thái {new_status}'})
            conn.rollback()
            return jsonify({'error': f'Yêu cầu trả hàng đã được xử lý ({ret["status"]})', 'code': 409}), 409

        if new_status == 'Approved':
            blocked = self_approval_response(ret.get('created_by_user_id'),
                                             user_id_by_username(cursor, current_identity()))
            if blocked:
                conn.rollback()
                return blocked

        refund_amount = Decimal('0.00')
        refund_status = 'None' if new_status == 'Rejected' else 'Pending'
        if new_status == 'Approved':
            cursor.execute("""
                SELECT ri.order_item_id, ri.quantity, oi.quantity AS line_qty, oi.line_net, oi.vat_amount
                FROM sales_return_item ri JOIN sales_order_item oi ON oi.id = ri.order_item_id
                WHERE ri.return_id=%s FOR UPDATE
            """, (ret['id'],))
            ri = cursor.fetchone()
            # Tính cả yêu cầu đã Received (sau khi nhập kho, trạng thái chuyển Approved→Received)
            cursor.execute("""
                SELECT COALESCE(SUM(x.quantity), 0) AS n
                FROM sales_return_item x JOIN sales_return r ON r.id = x.return_id
                WHERE x.order_item_id=%s AND r.status IN ('Approved','Received')
            """, (ri['order_item_id'],))
            approved_so_far = int(cursor.fetchone()['n'])
            if approved_so_far + int(ri['quantity']) > int(ri['line_qty']):
                conn.rollback()
                return jsonify({'error': 'Tổng số lượng trả vượt quá số lượng đơn hàng', 'code': 409}), 409
            # Hoàn theo tổng thanh toán (tiền hàng + VAT) của dòng, Decimal, làm tròn HALF_UP
            refund_amount = calc_refund(ri['line_net'], ri['vat_amount'], ri['line_qty'], ri['quantity'])
            cursor.execute("""
                UPDATE sales_return_item SET refund_amount=%s WHERE return_id=%s AND order_item_id=%s
            """, (refund_amount, ret['id'], ri['order_item_id']))

        cursor.execute("""
            UPDATE sales_return SET status=%s, refund_status=%s, reviewed_by_user_id=%s, reviewed_at=NOW()
            WHERE id=%s
        """, (new_status, refund_status, user_id_by_username(cursor, current_identity()), ret['id']))
        audit(cursor, 'RETURN_STATUS_CHANGED', entity_type='return', entity_id=rid,
              from_status=ret['status'], to_status=new_status,
              detail=f'Order={ret["OrderCode"]} Refund={refund_amount}')
        conn.commit()
        return jsonify({
            'message': 'Đã duyệt yêu cầu trả hàng' if new_status == 'Approved' else 'Đã từ chối yêu cầu trả hàng',
            'ReturnID': rid,
            'RefundAmount': float(refund_amount),  # Decimal -> số (Flask mặc định serialize Decimal thành chuỗi)
            'Note': 'Hàng chỉ được nhập kho khi xác nhận đã nhận hàng trả.',
        })
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def return_lots(cursor, ret, raw):
    """Lô nhận về của hàng trả (None nếu sản phẩm không theo dõi). Chỉ tự suy ra khi không thể nhầm."""
    cursor.execute("SELECT sku, tracking_mode, has_expiry FROM product WHERE id=%s", (ret['product_id'],))
    product = cursor.fetchone()
    if not product or product.get('tracking_mode', 'none') == 'none':
        if raw:
            raise ApiError('Sản phẩm không theo dõi lô', 400)
        return None
    quantity = int(ret['quantity'])
    issued = {}
    for r in bins.issued_lots(cursor, ret['order_id'], ret['product_id']):
        code = r['code'].upper()
        issued[code] = (r['lot_id'], issued.get(code, (None, 0))[1] + int(r['quantity']))
    issued = {code: v for code, v in issued.items() if v[1] > 0}
    if not raw:
        total = sum(q for _, q in issued.values())
        if len(issued) == 1 and quantity <= total:
            return [(next(iter(issued.values()))[0], quantity)]
        if issued and total == quantity:
            return list(issued.values())
        listed = ', '.join(f'{c} ({q})' for c, (_, q) in issued.items()) or 'không có ghi nhận'
        raise ApiError(f'Cần chọn lô của hàng trả (Lots). Đã xuất: {listed}', 409)
    if not issued:           # đơn xuất trước khi sản phẩm được theo dõi
        return [tuple(x) for x in receipt_lots(cursor, {**product, 'product_id': ret['product_id']}, raw, quantity)]
    lots, seen = [], set()
    for entry in raw if isinstance(raw, list) else []:
        entry = entry if isinstance(entry, dict) else {}
        code = str(entry.get('Code') or '').strip().upper()
        try:
            part = parse_int(entry.get('Quantity', 1))
        except (TypeError, ValueError):
            part = 0
        if code in seen or code not in issued or not 1 <= part <= issued[code][1]:
            raise ApiError(f'Lô {code or "?"} không khớp phần đã xuất cho đơn này', 409)
        seen.add(code)
        lots.append((issued[code][0], part))
    if sum(q for _, q in lots) != quantity:
        raise ApiError(f'Tổng theo lô phải bằng số lượng trả ({quantity})', 409)
    return lots


@app.route('/api/returns/<rid>/receive', methods=['POST'])
@limiter.limit("20 per minute")
def receive_return_order(rid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'WarehouseID', 'Lots'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    warehouse_code = str(clean.get('WarehouseID') or '').strip()

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT r.id, r.order_id, r.status, o.code AS OrderCode, oi.product_id, ri.quantity
            FROM sales_return r
            JOIN sales_order o ON o.id = r.order_id
            JOIN sales_return_item ri ON ri.return_id = r.id
            JOIN sales_order_item oi ON oi.id = ri.order_item_id
            WHERE r.code=%s FOR UPDATE
        """, (rid,))
        ret = cursor.fetchone()
        if not ret:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy yêu cầu trả hàng', 'code': 404}), 404
        if ret['status'] == 'Received':
            conn.commit()
            return jsonify({'message': 'Hàng trả đã được nhập kho trước đó', 'ReturnID': rid})
        if ret['status'] != 'Approved':
            conn.rollback()
            return jsonify({'error': 'Chỉ nhận hàng trả đã được duyệt', 'code': 409}), 409
        if warehouse_code:
            warehouse_pk = id_of(cursor, 'warehouse', warehouse_code)
        else:
            cursor.execute("""
                SELECT m.warehouse_id FROM stock_movement m
                JOIN sales_shipment s ON m.reference_type='SalesShipment' AND m.reference_id = s.id
                WHERE s.order_id=%s AND m.product_id=%s AND m.movement_type='SalesIssue'
                ORDER BY m.id DESC LIMIT 1
            """, (ret['order_id'], ret['product_id']))
            origin = cursor.fetchone()
            if not origin:
                # Không đoán kho (trước đây mặc định 'W001' có thể nhập nhầm kho hoặc không tồn tại)
                conn.rollback()
                return jsonify({
                    'error': 'Không xác định được kho xuất gốc của đơn. Vui lòng chọn WarehouseID nhập hàng trả.',
                    'code': 409,
                }), 409
            warehouse_pk = origin['warehouse_id']
            cursor.execute("SELECT code FROM warehouse WHERE id=%s", (warehouse_pk,))
            warehouse_code = cursor.fetchone()['code']
        if not warehouse_pk:
            conn.rollback()
            return jsonify({'error': 'Kho không tồn tại', 'code': 400}), 400

        user_id = user_id_by_username(cursor, current_identity())
        supply.lock_products(cursor, [ret['product_id']])
        lots = return_lots(cursor, ret, clean.get('Lots'))
        res = stock_change(cursor, ret['product_id'], warehouse_pk, int(ret['quantity']), 'SalesReturn',
                           'SalesReturn', ret['id'], f'Hoàn hàng từ đơn {ret["OrderCode"]}', user_id, lots=lots)
        supply.recompute(cursor, [ret['product_id']], f'Nhập kho hàng trả {rid}', user_id)
        cursor.execute("""
            UPDATE sales_return SET status='Received', refund_status='Pending', received_at=NOW(),
                   received_by_user_id=%s WHERE id=%s
        """, (user_id, ret['id']))
        audit(cursor, 'RETURN_RECEIVED', entity_type='return', entity_id=rid,
              from_status='Approved', to_status='Received',
              detail=f'Order={ret["OrderCode"]} Warehouse={warehouse_code} Qty={ret["quantity"]}')
        conn.commit()
        return jsonify({
            'message': 'Đã nhập kho hàng trả',
            'ReturnID': rid,
            'Status': 'Received',
            'WarehouseID': warehouse_code,
            'InventoryID': str(res['BalanceID']),
            'OldQuantity': res['OldQuantity'],
            'NewQuantity': res['NewQuantity'],
            'AdjustmentID': res['MovementID'],
        })
    except ApiError as e:
        if conn: conn.rollback()
        return api_error_response(e)
    except ValueError as e:
        if conn: conn.rollback()
        return jsonify({'error': str(e), 'code': 409}), 409
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# ══════════════════════════════════════════════════════
#  STOCKTAKE (CYCLE COUNT)
# ══════════════════════════════════════════════════════

STOCKTAKE_SELECT = """
    SELECT s.code AS SessionID, w.code AS WarehouseID, s.status AS Status,
           cb.username AS CreatedBy, s.created_at AS CreatedAt,
           fb.username AS CompletedBy, s.completed_at AS CompletedAt, w.name AS WarehouseName
    FROM stocktake_session s
    JOIN warehouse w ON w.id = s.warehouse_id
    LEFT JOIN app_user cb ON cb.id = s.created_by_user_id
    LEFT JOIN app_user fb ON fb.id = s.completed_by_user_id
"""


@app.route('/api/stocktake-sessions', methods=['GET'])
@limiter.limit("30 per minute")
def get_stocktake_sessions():
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(STOCKTAKE_SELECT.replace("w.name AS WarehouseName", """w.name AS WarehouseName,
           (SELECT COUNT(*) FROM stocktake_item i WHERE i.session_id = s.id) AS ItemCount""")
                   + " ORDER BY s.created_at DESC, s.id DESC")
    data = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(data))

@app.route('/api/stocktake-sessions', methods=['POST'])
@limiter.limit("10 per minute")
def create_stocktake_session():
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    clean, err_msg = extract_whitelisted_fields(d, {'WarehouseID'})
    if err_msg:
        return jsonify({'error': err_msg, 'code': 400}), 400
    warehouse_code = str(clean.get('WarehouseID') or '').strip()
    if not warehouse_code:
        return jsonify({'error': 'Thiếu WarehouseID', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        warehouse_pk = id_of(cursor, 'warehouse', warehouse_code, lock=True)
        if not warehouse_pk:
            conn.rollback()
            return jsonify({'error': 'Kho không tồn tại', 'code': 400}), 400
        cursor.execute("SELECT product_id, on_hand FROM stock_balance WHERE warehouse_id=%s FOR UPDATE", (warehouse_pk,))
        rows = cursor.fetchall()
        if not rows:
            conn.rollback()
            return jsonify({'error': 'Kho chưa có bản ghi tồn kho để kiểm kê', 'code': 400}), 400
        # Cấp mã trước: khóa doc_sequence tuần tự hóa việc tạo phiên (kể cả khác kho), nên câu
        # kiểm tra phiên mở bên dưới không deadlock gap lock. Bị từ chối thì rollback trả lại số.
        session_code = next_code(cursor, 'ST', 'ST')
        cursor.execute("""
            SELECT code FROM stocktake_session WHERE warehouse_id=%s AND status<>'Completed'
            LIMIT 1 FOR UPDATE
        """, (warehouse_pk,))
        open_session = cursor.fetchone()
        if open_session:
            conn.rollback()
            return jsonify({'error': f'Kho đang có phiên kiểm kê chưa hoàn tất: {open_session["code"]}',
                            'code': 409}), 409
        cursor.execute("""
            INSERT INTO stocktake_session (code, warehouse_id, status, created_by_user_id)
            VALUES (%s, %s, 'Draft', %s)
        """, (session_code, warehouse_pk, user_id_by_username(cursor, current_identity())))
        session_pk = cursor.lastrowid
        for row in rows:
            cursor.execute("""
                INSERT INTO stocktake_item (session_id, product_id, system_qty, counted_qty) VALUES (%s, %s, %s, NULL)
            """, (session_pk, row['product_id'], int(row['on_hand'])))
        audit(cursor, 'STOCKTAKE_CREATED', entity_type='stocktake', entity_id=str(session_code)[:40])
        conn.commit()
        return jsonify({
            'message': 'Đã tạo phiên kiểm kê',
            'SessionID': session_code,
            'ItemCount': len(rows),
        }), 201
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/api/stocktake-sessions/<sid>', methods=['GET'])
@limiter.limit("30 per minute")
def get_stocktake_session(sid):
    err = admin_required()
    if err: return err
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(STOCKTAKE_SELECT + " WHERE s.code=%s", (sid,))
    session = cursor.fetchone()
    if not session:
        cursor.close(); conn.close()
        return jsonify({'error': 'Không tìm thấy phiên kiểm kê', 'code': 404}), 404
    cursor.execute("""
        SELECT s.code AS SessionID, p.sku AS ProductID, i.system_qty AS SystemQuantity,
               i.counted_qty AS ActualQuantity, i.difference AS Difference, p.name AS ProductName, u.code AS Unit
        FROM stocktake_item i
        JOIN stocktake_session s ON s.id = i.session_id
        JOIN product p ON p.id = i.product_id
        JOIN unit_of_measure u ON u.id = p.uom_id
        WHERE s.code=%s
        ORDER BY p.name
    """, (sid,))
    session['items'] = cursor.fetchall()
    cursor.close(); conn.close()
    return jsonify(json_safe(session))

@app.route('/api/stocktake-sessions/<sid>/items', methods=['PATCH'])
@limiter.limit("30 per minute")
def update_stocktake_items(sid):
    err = admin_required()
    if err: return err
    d = request.get_json(silent=True) or {}
    entries = d.get('Items') if isinstance(d.get('Items'), list) else [d]
    if not entries:
        return jsonify({'error': 'Thiếu dữ liệu kiểm kê', 'code': 400}), 400

    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, status, warehouse_id FROM stocktake_session WHERE code=%s FOR UPDATE", (sid,))
        session = cursor.fetchone()
        if not session:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy phiên kiểm kê', 'code': 404}), 404
        if session['status'] == 'Completed':
            conn.rollback()
            return jsonify({'error': 'Phiên kiểm kê đã hoàn tất, không thể sửa', 'code': 409}), 409

        updated = 0
        for entry in entries:
            if not isinstance(entry, dict):
                conn.rollback()
                return jsonify({'error': 'Dữ liệu kiểm kê không hợp lệ', 'code': 400}), 400
            product_id = str(entry.get('ProductID') or '').strip()
            if not product_id:
                conn.rollback()
                return jsonify({'error': 'Thiếu ProductID', 'code': 400}), 400
            try:
                actual_quantity = parse_int(entry.get('ActualQuantity'))
            except (TypeError, ValueError):
                conn.rollback()
                return jsonify({'error': f'ActualQuantity không hợp lệ cho {product_id}', 'code': 400}), 400
            if actual_quantity < 0:
                conn.rollback()
                return jsonify({'error': 'Số lượng thực tế không được âm', 'code': 400}), 400
            cursor.execute("""
                SELECT i.product_id, i.counted_qty FROM stocktake_item i JOIN product p ON p.id = i.product_id
                WHERE i.session_id=%s AND p.sku=%s FOR UPDATE
            """, (session['id'], product_id))
            line = cursor.fetchone()
            if not line:
                conn.rollback()
                return jsonify({'error': f'Sản phẩm {product_id} không thuộc phiên kiểm kê', 'code': 400}), 400
            # Giao diện gửi lại mọi dòng đã nhập mỗi lần lưu: số đếm không đổi thì giữ nguyên mốc
            # system_qty, nếu không biến động sau lúc đếm sẽ bị ghi đè khi hoàn tất.
            if line['counted_qty'] is None or int(line['counted_qty']) != actual_quantity:
                cursor.execute("""
                    SELECT on_hand FROM stock_balance WHERE warehouse_id=%s AND product_id=%s FOR UPDATE
                """, (session['warehouse_id'], line['product_id']))
                balance = cursor.fetchone()
                cursor.execute("""
                    UPDATE stocktake_item SET counted_qty=%s, system_qty=%s
                    WHERE session_id=%s AND product_id=%s
                """, (actual_quantity, int(balance['on_hand']) if balance else 0,
                      session['id'], line['product_id']))
            updated += 1

        if session['status'] == 'Draft':
            cursor.execute("UPDATE stocktake_session SET status='In_Progress' WHERE id=%s", (session['id'],))
        audit(cursor, 'STOCKTAKE_ITEMS_UPDATED', entity_type='stocktake', entity_id=str(sid)[:40])
        conn.commit()
        return jsonify({'message': 'Đã cập nhật số lượng thực tế', 'Updated': updated})
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route('/api/stocktake-sessions/<sid>/complete', methods=['PATCH'])
@limiter.limit("10 per minute")
def complete_stocktake_session(sid):
    err = admin_required()
    if err: return err
    conn = None
    cursor = None
    try:
        conn = get_connection()
        conn.start_transaction(isolation_level=supply.ISOLATION)
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, status, warehouse_id FROM stocktake_session WHERE code=%s FOR UPDATE", (sid,))
        session = cursor.fetchone()
        if not session:
            conn.rollback()
            return jsonify({'error': 'Không tìm thấy phiên kiểm kê', 'code': 404}), 404
        if session['status'] == 'Completed':
            conn.commit()
            return jsonify({'message': 'Phiên kiểm kê đã hoàn tất trước đó', 'SessionID': sid, 'AdjustedCount': 0})

        cursor.execute("SELECT product_id, system_qty, counted_qty FROM stocktake_item WHERE session_id=%s FOR UPDATE",
                       (session['id'],))
        items = cursor.fetchall()
        if not items:
            conn.rollback()
            return jsonify({'error': 'Phiên kiểm kê không có sản phẩm', 'code': 400}), 400

        user_id = user_id_by_username(cursor, current_identity())
        adjusted = 0
        skipped = 0
        changed_products = [i['product_id'] for i in items
                            if i['counted_qty'] is not None and int(i['counted_qty']) != int(i['system_qty'])]
        supply.lock_products(cursor, changed_products)
        for item in items:
            if item['counted_qty'] is None:
                continue
            # Chênh lệch tại thời điểm đếm, cộng vào tồn hiện tại để giữ biến động phát sinh sau đó
            delta = int(item['counted_qty']) - int(item['system_qty'])
            if not delta:
                continue
            cursor.execute("""
                SELECT on_hand FROM stock_balance WHERE product_id=%s AND warehouse_id=%s FOR UPDATE
            """, (item['product_id'], session['warehouse_id']))
            balance = cursor.fetchone()
            if not balance:
                skipped += 1
                continue
            stock_change(cursor, item['product_id'], session['warehouse_id'], delta, 'StocktakeAdjustment',
                         'Stocktake', session['id'], 'Điều chỉnh theo kiểm kê', user_id)
            adjusted += 1

        supply.recompute(cursor, changed_products, f'Kiểm kê {sid}', user_id)
        cursor.execute("""
            UPDATE stocktake_session SET status='Completed', completed_by_user_id=%s, completed_at=NOW() WHERE id=%s
        """, (user_id, session['id']))
        audit(cursor, 'STOCKTAKE_COMPLETED', entity_type='stocktake', entity_id=sid,
              to_status='Completed', detail=f'Adjusted={adjusted} Skipped={skipped}')
        conn.commit()
        return jsonify({
            'message': 'Hoàn tất kiểm kê',
            'SessionID': sid,
            'AdjustedCount': adjusted,
            'SkippedCount': skipped,
        })
    except ValueError as e:
        if conn: conn.rollback()
        return jsonify({'error': str(e), 'code': 409}), 409
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# ══════════════════════════════════════════════════════
#  DASHBOARD
# ══════════════════════════════════════════════════════

# K10: doanh thu = tiền hàng (chưa VAT) của đơn Completed, trừ phần hàng trả đã nhập kho
NET_SALES_FROM = """
    FROM sales_order o
    JOIN v_sales_order_total t ON t.order_id = o.id
    LEFT JOIN (SELECT r.order_id, SUM(ROUND(oi.line_net * ri.quantity / oi.quantity, 2)) AS returned
                 FROM sales_return r
                 JOIN sales_return_item ri ON ri.return_id = r.id
                 JOIN sales_order_item oi ON oi.id = ri.order_item_id
                WHERE r.status = 'Received' GROUP BY r.order_id) rt ON rt.order_id = o.id
    LEFT JOIN sales_order_closure cl ON cl.order_id = o.id
    WHERE o.status = 'Completed'
"""
NET_SALES_SUM = "COALESCE(SUM(t.subtotal - COALESCE(cl.reduced_subtotal, 0) - COALESCE(rt.returned, 0)), 0)"
# giá trị tồn theo giá vốn của NCC ưu tiên, chưa có thì theo giá niêm yết
UNIT_VALUE_SQL = ("COALESCE((SELECT sp.unit_cost FROM supplier_product sp "
                  "WHERE sp.product_id = p.id AND sp.is_preferred = 1 LIMIT 1), p.list_price)")


@app.route('/api/dashboard/summary', methods=['GET'])
@limiter.limit("30 per minute")
def get_dashboard_summary():
    err = admin_required()
    if err: return err
    try:
        low_stock_threshold = max(parse_int(request.args.get('low_stock', 50)), 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'low_stock không hợp lệ', 'code': 400}), 400

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            (SELECT COUNT(*) FROM product WHERE deleted_at IS NULL) AS ProductCount,
            (SELECT COUNT(*) FROM supplier WHERE deleted_at IS NULL) AS SupplierCount,
            (SELECT COUNT(*) FROM warehouse WHERE deleted_at IS NULL) AS WarehouseCount,
            (SELECT COUNT(*) FROM customer WHERE deleted_at IS NULL) AS CustomerCount,
            (SELECT COUNT(*) FROM customer WHERE customer_type='Business' AND status='Active' AND deleted_at IS NULL) AS OrganizationCount,
            (SELECT COUNT(*) FROM app_user WHERE role_code IN ('org_manager','org_staff') AND status='Active'
                AND deleted_at IS NULL) AS OrgUserCount,
            (SELECT COALESCE(SUM(on_hand),0) FROM stock_balance) AS InventoryUnits,
            (SELECT COUNT(*) FROM stock_balance WHERE on_hand < %s) AS LowStockCount
    """, (low_stock_threshold,))
    totals = cursor.fetchone() or {}

    cursor.execute(f"""
        SELECT COALESCE(SUM(b.on_hand * {UNIT_VALUE_SQL}), 0) AS InventoryValue
        FROM stock_balance b JOIN product p ON p.id = b.product_id
    """)
    totals['InventoryValue'] = float((cursor.fetchone() or {}).get('InventoryValue') or 0)

    cursor.execute("SELECT status AS Status, COUNT(*) AS Count FROM sales_order GROUP BY status")
    order_status = {r['Status']: int(r['Count']) for r in cursor.fetchall()}
    cursor.execute(f"SELECT {NET_SALES_SUM} AS Revenue {NET_SALES_FROM}")
    revenue_row = cursor.fetchone() or {}
    cursor.execute(f"SELECT {NET_SALES_SUM} AS TodayRevenue {NET_SALES_FROM} AND o.order_date = CURDATE()")
    today_row = cursor.fetchone() or {}
    cursor.execute("""
        SELECT COUNT(*) AS TotalOrders, COALESCE(SUM(order_date = CURDATE()), 0) AS TodayOrders
        FROM sales_order WHERE status NOT IN ('Cancelled','Rejected')
    """)
    count_row = cursor.fetchone() or {}

    cursor.execute("SELECT status AS Status, COUNT(*) AS Count FROM purchase_order GROUP BY status")
    po_status = {r['Status']: int(r['Count']) for r in cursor.fetchall()}
    cursor.execute("SELECT status AS Status, COUNT(*) AS Count FROM purchase_requisition GROUP BY status")
    pr_status = {r['Status']: int(r['Count']) for r in cursor.fetchall()}
    cursor.execute("SELECT status AS Status, COUNT(*) AS Count FROM customer_purchase_request GROUP BY status")
    cpr_status = {r['Status']: int(r['Count']) for r in cursor.fetchall()}
    cursor.execute("SELECT status AS Status, COUNT(*) AS Count FROM sales_return GROUP BY status")
    return_status = {r['Status']: int(r['Count']) for r in cursor.fetchall()}

    cursor.execute(f"""
        SELECT DATE_FORMAT(o.order_date, '%Y-%m') AS Month, {NET_SALES_SUM} AS Revenue
        {NET_SALES_FROM} AND o.order_date >= DATE_SUB(CURDATE(), INTERVAL 5 MONTH)
        GROUP BY DATE_FORMAT(o.order_date, '%Y-%m')
        ORDER BY Month
    """)
    monthly_revenue = cursor.fetchall()

    cursor.execute("""
        SELECT CAST(b.id AS CHAR) AS InventoryID, p.sku AS ProductID, p.name AS ProductName, u.code AS Unit,
               w.code AS WarehouseID, w.name AS WarehouseName, b.on_hand AS QuantityAvailable
        FROM stock_balance b
        JOIN product p ON p.id = b.product_id
        JOIN unit_of_measure u ON u.id = p.uom_id
        JOIN warehouse w ON w.id = b.warehouse_id
        WHERE b.on_hand < %s
        ORDER BY b.on_hand ASC
        LIMIT 10
    """, (low_stock_threshold,))
    low_stock_items = cursor.fetchall()

    cursor.execute(f"""
        SELECT m.id AS TransactionID, m.movement_type AS TransactionType, p.sku AS ProductID,
               p.name AS ProductName, w.code AS WarehouseID, m.quantity_delta AS QuantityChange,
               m.quantity_after AS QuantityAfter, {MOVEMENT_REF_CODE} AS ReferenceID,
               mu.username AS PerformedBy, m.created_at AS CreatedAt
        {MOVEMENT_FROM}
        ORDER BY m.created_at DESC, m.id DESC
        LIMIT 10
    """)
    recent_transactions = cursor.fetchall()

    # Aggregate value by CATEGORY (never product names) for the ERP dashboard charts
    cursor.execute(f"""
        SELECT COALESCE(pc.name, 'Khác') AS Category,
               COALESCE(SUM(b.on_hand),0) AS Units,
               COALESCE(SUM(b.on_hand * {UNIT_VALUE_SQL}),0) AS Value
        FROM stock_balance b
        JOIN product p ON p.id = b.product_id
        LEFT JOIN product_category pc ON pc.id = p.category_id
        GROUP BY pc.name
        ORDER BY Value DESC
    """)
    inventory_by_category = cursor.fetchall()

    cursor.execute("""
        SELECT DATE_FORMAT(created_at, '%Y-%m') AS Month,
               COALESCE(SUM(CASE WHEN quantity_delta > 0 THEN quantity_delta ELSE 0 END),0) AS Inbound,
               COALESCE(SUM(CASE WHEN quantity_delta < 0 THEN -quantity_delta ELSE 0 END),0) AS Outbound
        FROM stock_movement
        WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 5 MONTH)
          AND movement_type <> 'BinTransfer'          -- chuyển vị trí không phải nhập/xuất
        GROUP BY DATE_FORMAT(created_at, '%Y-%m')
        ORDER BY Month
    """)
    goods_flow = cursor.fetchall()

    cursor.execute("""
        SELECT s.code AS SupplierID, s.name AS SupplierName,
               COALESCE(SUM(t.subtotal),0) AS PurchaseValue, COUNT(*) AS OrderCount
        FROM v_purchase_order_total t
        JOIN supplier s ON s.id = t.supplier_id
        WHERE t.status <> 'Cancelled'
        GROUP BY s.code, s.name
        ORDER BY PurchaseValue DESC
        LIMIT 5
    """)
    top_suppliers = cursor.fetchall()
    cursor.close(); conn.close()

    return jsonify(json_safe({
        'totals': {
            **totals,
            'Revenue': float(revenue_row.get('Revenue') or 0),
            'TotalOrders': int(count_row.get('TotalOrders') or 0),
            'TodayRevenue': float(today_row.get('TodayRevenue') or 0),
            'TodayOrders': int(count_row.get('TodayOrders') or 0),
            'PendingPR': pr_status.get('Pending_Approval', 0),
            'PendingCPR': cpr_status.get('Submitted', 0),
            'PendingReturns': return_status.get('Pending', 0),
            'OpenPOs': sum(po_status.get(s, 0) for s in ('Ordered', 'Partially_Received')),
        },
        'ordersByStatus': order_status,
        'purchaseOrdersByStatus': po_status,
        'purchaseRequisitionsByStatus': pr_status,
        'customerRequestsByStatus': cpr_status,
        'returnsByStatus': return_status,
        'monthlyRevenue': monthly_revenue,
        'inventoryByCategory': inventory_by_category,
        'goodsFlow': goods_flow,
        'topSuppliers': top_suppliers,
        'lowStockItems': low_stock_items,
        'recentTransactions': recent_transactions,
        'lowStockThreshold': low_stock_threshold,
    }))


@app.route('/api/dashboard/org', methods=['GET'])
@limiter.limit("30 per minute")
def get_org_dashboard():
    claims = get_jwt()
    role = claims.get('role')
    org_id = claims.get('organization_id')
    if role not in ORG_ROLES or not org_id:
        return jsonify({'error': 'Forbidden: Chỉ tài khoản tổ chức mới truy cập', 'code': 403}), 403

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"""
        SELECT {ORG_COLS} FROM customer c WHERE c.code=%s AND c.deleted_at IS NULL
    """, (org_id,))
    organization = cursor.fetchone()
    if not organization:
        cursor.close(); conn.close()
        return jsonify({'error': 'Không tìm thấy tổ chức', 'code': 404}), 404
    customer_pk = id_of(cursor, 'customer', org_id)

    cursor.execute("SELECT status AS Status, COUNT(*) AS Count FROM customer_purchase_request WHERE customer_id=%s GROUP BY status", (customer_pk,))
    cpr_status = {r['Status']: int(r['Count']) for r in cursor.fetchall()}
    cursor.execute("""
        SELECT status AS Status, COUNT(*) AS Count, COALESCE(SUM(subtotal),0) AS Amount
        FROM v_sales_order_total WHERE customer_id=%s GROUP BY status
    """, (customer_pk,))
    order_rows = cursor.fetchall()
    order_status = {r['Status']: int(r['Count']) for r in order_rows}
    cursor.execute(f"SELECT {NET_SALES_SUM} AS Spend {NET_SALES_FROM} AND o.customer_id=%s", (customer_pk,))
    spend_row = cursor.fetchone() or {}
    cursor.execute("""
        SELECT r.status AS Status, COUNT(*) AS Count
        FROM sales_return r JOIN sales_order o ON o.id = r.order_id WHERE o.customer_id=%s GROUP BY r.status
    """, (customer_pk,))
    return_status = {r['Status']: int(r['Count']) for r in cursor.fetchall()}
    cursor.execute("""
        SELECT COUNT(*) AS Count FROM app_user WHERE customer_id=%s AND status='Active' AND deleted_at IS NULL
          AND role_code IN ('org_manager','org_staff')
    """, (customer_pk,))
    member_count = int((cursor.fetchone() or {}).get('Count') or 0)

    cursor.execute("""
        SELECT r.code AS CPRID, r.created_at AS RequestDate, r.status AS Status,
               COALESCE(t.total_estimated, 0) AS TotalEstimated, r.note AS Note
        FROM customer_purchase_request r JOIN v_cpr_total t ON t.cpr_id = r.id
        WHERE r.customer_id=%s ORDER BY r.created_at DESC, r.id DESC LIMIT 5
    """, (customer_pk,))
    recent_requests = cursor.fetchall()
    cursor.execute("""
        SELECT o.code AS OrderID, o.order_date AS OrderDate,
               (SELECT p.sku FROM sales_order_item i JOIN product p ON p.id = i.product_id
                 WHERE i.order_id = o.id ORDER BY i.line_no LIMIT 1) AS ProductID,
               (SELECT COALESCE(SUM(i.quantity), 0) FROM sales_order_item i WHERE i.order_id = o.id) AS Quantity,
               t.subtotal AS Bill, o.status AS Status
        FROM sales_order o JOIN v_sales_order_total t ON t.order_id = o.id
        WHERE o.customer_id=%s ORDER BY o.order_date DESC, o.id DESC LIMIT 5
    """, (customer_pk,))
    recent_orders = cursor.fetchall()
    cursor.execute("""
        SELECT r.code AS ReturnID, o.code AS OriginalOrderID, p.sku AS ProductID, ri.quantity AS Quantity,
               r.status AS Status, ri.refund_amount AS RefundAmount, r.created_at AS CreatedAt
        FROM sales_return r
        JOIN sales_order o ON o.id = r.order_id
        JOIN sales_return_item ri ON ri.return_id = r.id
        JOIN sales_order_item oi ON oi.id = ri.order_item_id
        JOIN product p ON p.id = oi.product_id
        WHERE o.customer_id=%s ORDER BY r.created_at DESC, r.id DESC LIMIT 5
    """, (customer_pk,))
    recent_returns = cursor.fetchall()
    cursor.close(); conn.close()

    return jsonify(json_safe({
        'organization': organization,
        'totals': {
            'MemberCount': member_count,
            'PendingRequests': cpr_status.get('Submitted', 0),
            'ApprovedRequests': cpr_status.get('Approved', 0),
            'TotalOrders': sum(n for k, n in order_status.items() if k not in ('Cancelled', 'Rejected')),
            'TotalSpend': float(spend_row.get('Spend') or 0),
            'ActiveOrders': sum(order_status.get(s, 0) for s in ('Pending', 'Accepted', 'Processing')),
            'PendingReturns': return_status.get('Pending', 0),
        },
        'requestsByStatus': cpr_status,
        'ordersByStatus': order_status,
        'returnsByStatus': return_status,
        'recentRequests': recent_requests,
        'recentOrders': recent_orders,
        'recentReturns': recent_returns,
    }))


# ══════════════════════════════════════════════════════
#  RUN
# ══════════════════════════════════════════════════════

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
    
    

