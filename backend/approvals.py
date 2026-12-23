"""Phase 4.5: quy trình phê duyệt nhiều bước cho PR và PO. Không có quy trình đang bật => luật cũ.
Người gọi phải khóa dòng chứng từ TRƯỚC khi gọi decide (tránh khóa chéo)."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

DOC_TYPES = ('PR', 'PO')
MAX_STEPS = 5
MAX_DELEGATION_DAYS = 90


class ApprovalError(Exception):
    def __init__(self, message, status=409, error_code=None):
        super().__init__(message)
        self.message, self.status, self.error_code = message, status, error_code


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def admins(cursor):
    """{username: id} của các tài khoản nội bộ đang hoạt động."""
    cursor.execute("SELECT id, username FROM app_user WHERE role_code='admin' AND deleted_at IS NULL "
                   "AND status='Active' ORDER BY username")
    return {r['username']: r['id'] for r in cursor.fetchall()}


# ── Định nghĩa ─────────────────────────────────────────────────────────────
def publish(cursor, doc_type, steps, user_id):
    if doc_type not in DOC_TYPES:
        raise ApprovalError('DocType phải là PR hoặc PO', 400)
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ApprovalError(f'Cần 1-{MAX_STEPS} bước', 400)
    known, clean = admins(cursor), []
    for number, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            raise ApprovalError(f'Bước {number} không hợp lệ', 400)
        name = str(step.get('Name') or '').strip()[:100]
        try:
            minimum = Decimal(str(step.get('MinAmount') or 0))
            hours = int(step.get('DueHours'))
        except (ArithmeticError, TypeError, ValueError):
            raise ApprovalError(f'Bước {number}: MinAmount/DueHours không hợp lệ', 400)
        names = step.get('Approvers')
        if not name or not minimum.is_finite() or not 0 <= minimum < Decimal('1e15') or not 1 <= hours <= 720:
            raise ApprovalError(f'Bước {number}: cần tên, ngưỡng không âm và hạn 1-720 giờ', 400)
        if not isinstance(names, list) or not 1 <= len(names) <= 10 or len(set(map(str, names))) != len(names) \
                or any(str(n) not in known for n in names):
            raise ApprovalError(f'Bước {number}: Approvers phải là 1-10 tài khoản admin đang hoạt động, không lặp', 400)
        if number == 1 and minimum != 0:
            raise ApprovalError('Bước 1 phải áp dụng cho mọi giá trị (MinAmount = 0)', 400)
        clean.append((name, minimum, hours, [known[str(n)] for n in names]))
    cursor.execute("SELECT COALESCE(MAX(version), 0) AS v FROM workflow_version WHERE doc_type=%s FOR UPDATE",
                   (doc_type,))
    version = int(cursor.fetchone()['v']) + 1
    cursor.execute("UPDATE workflow_version SET active=0 WHERE doc_type=%s AND active=1", (doc_type,))
    cursor.execute("INSERT INTO workflow_version (doc_type, version, active, created_by_user_id) "
                   "VALUES (%s, %s, 1, %s)", (doc_type, version, user_id))
    version_id = cursor.lastrowid
    for number, (name, minimum, hours, users) in enumerate(clean, 1):
        cursor.execute("INSERT INTO workflow_step (version_id, step_no, name, min_amount, due_hours) "
                       "VALUES (%s, %s, %s, %s, %s)", (version_id, number, name, minimum, hours))
        step_id = cursor.lastrowid
        for uid in users:
            cursor.execute("INSERT INTO workflow_step_approver (step_id, user_id) VALUES (%s, %s)", (step_id, uid))
    return version


def disable(cursor, doc_type):
    if doc_type not in DOC_TYPES:
        raise ApprovalError('DocType phải là PR hoặc PO', 400)
    cursor.execute("UPDATE workflow_version SET active=0 WHERE doc_type=%s AND active=1", (doc_type,))


def step_approvers(cursor, step_id):
    cursor.execute("SELECT u.id, u.username FROM workflow_step_approver a JOIN app_user u ON u.id=a.user_id "
                   "WHERE a.step_id=%s ORDER BY u.username", (step_id,))
    return {r['id']: r['username'] for r in cursor.fetchall()}


def definitions(cursor):
    result = []
    for doc_type in DOC_TYPES:
        cursor.execute("SELECT id, version FROM workflow_version WHERE doc_type=%s AND active=1", (doc_type,))
        active = cursor.fetchone()
        steps = []
        if active:
            cursor.execute("SELECT id, step_no, name, min_amount, due_hours FROM workflow_step "
                           "WHERE version_id=%s ORDER BY step_no", (active['id'],))
            for s in cursor.fetchall():
                steps.append({'StepNo': s['step_no'], 'Name': s['name'], 'MinAmount': s['min_amount'],
                              'DueHours': s['due_hours'],
                              'Approvers': list(step_approvers(cursor, s['id']).values())})
        result.append({'DocType': doc_type, 'Active': bool(active), 'Version': active['version'] if active else None,
                       'Steps': steps})
    return {'Workflows': result, 'Users': list(admins(cursor))}


# ── Hồ sơ duyệt ────────────────────────────────────────────────────────────
def amount_of(cursor, doc_type, doc_id):
    if doc_type == 'PO':
        cursor.execute("SELECT COALESCE(SUM(i.line_total), 0) + MAX(po.shipping_fee) AS amount "
                       "FROM purchase_order po JOIN purchase_order_item i ON i.po_id=po.id WHERE po.id=%s", (doc_id,))
    else:       # PR chưa có giá: ước tính theo giá mua của NCC ưu tiên, không có thì giá niêm yết
        cursor.execute("SELECT COALESCE(SUM(i.quantity * COALESCE(sp.unit_cost, p.list_price)), 0) AS amount "
                       "FROM purchase_requisition_item i JOIN product p ON p.id=i.product_id "
                       "LEFT JOIN supplier_product sp ON sp.product_id=p.id AND sp.is_preferred=1 "
                       "WHERE i.pr_id=%s", (doc_id,))
    return cursor.fetchone()['amount'] or Decimal(0)


def latest(cursor, doc_type, doc_id, lock=False):
    cursor.execute("SELECT * FROM approval_instance WHERE doc_type=%s AND doc_id=%s ORDER BY id DESC LIMIT 1"
                   + (" FOR UPDATE" if lock else ""), (doc_type, doc_id))
    return cursor.fetchone()


def submit(cursor, doc_type, doc_id, creator_id):
    """Gọi ngay sau khi tạo chứng từ. Trả id hồ sơ, None nếu không có quy trình đang bật."""
    cursor.execute("SELECT id FROM workflow_version WHERE doc_type=%s AND active=1", (doc_type,))
    version = cursor.fetchone()
    if not version:
        return None
    amount, now = amount_of(cursor, doc_type, doc_id), utc_now()
    cursor.execute("SELECT id, due_hours FROM workflow_step WHERE version_id=%s AND min_amount <= %s "
                   "ORDER BY step_no", (version['id'], amount))
    steps = cursor.fetchall()
    cursor.execute("INSERT INTO approval_instance (doc_type, doc_id, version_id, amount, created_by_user_id, "
                   "created_at) VALUES (%s, %s, %s, %s, %s, %s)",
                   (doc_type, doc_id, version['id'], amount, creator_id, now))
    instance = cursor.lastrowid
    for seq, step in enumerate(steps, 1):
        cursor.execute("INSERT INTO approval_step (instance_id, seq, step_id, due_at) VALUES (%s, %s, %s, %s)",
                       (instance, seq, step['id'], now + timedelta(hours=step['due_hours']) if seq == 1 else None))
    return instance


def require_approved(cursor, doc_type, doc_id):
    found = latest(cursor, doc_type, doc_id)
    if found and found['status'] != 'Approved':
        raise ApprovalError('Đơn mua chưa được phê duyệt xong theo quy trình', 409, 'APPROVAL_REQUIRED')


def cancel(cursor, doc_type, doc_id):
    cursor.execute("UPDATE approval_instance SET status='Cancelled', closed_at=%s WHERE doc_type=%s AND doc_id=%s "
                   "AND status='Pending'", (utc_now(), doc_type, doc_id))


def delegators(cursor, user_id, today=None):
    today = today or date.today()
    cursor.execute("SELECT d.from_user_id FROM approval_delegation d JOIN app_user u ON u.id=d.from_user_id "
                   "AND u.role_code='admin' AND u.status='Active' AND u.deleted_at IS NULL "
                   "WHERE d.to_user_id=%s AND d.revoked_at IS NULL AND d.start_date <= %s AND d.end_date >= %s",
                   (user_id, today, today))
    return [r['from_user_id'] for r in cursor.fetchall()]


def principal_for(cursor, instance, approvers, user_id):
    """Người dùng này được quyết định bước hiện tại thay mặt ai; ném ApprovalError nếu không được."""
    creator = instance['created_by_user_id']
    if user_id == creator:
        raise ApprovalError('Bạn không thể tự duyệt chứng từ do chính mình tạo. Cần một người khác duyệt.',
                            403, 'SELF_APPROVAL')
    cursor.execute("SELECT actor_user_id, principal_user_id FROM approval_action WHERE instance_id=%s FOR UPDATE",
                   (instance['id'],))
    acted = {u for r in cursor.fetchall() for u in (r['actor_user_id'], r['principal_user_id'])}
    if user_id in acted:
        raise ApprovalError('Bạn đã duyệt một bước của chứng từ này; bước sau cần người khác', 403, 'ALREADY_ACTED')
    for candidate in [user_id] + delegators(cursor, user_id):
        if candidate in approvers and candidate != creator and candidate not in acted:
            return candidate
    raise ApprovalError('Bạn không nằm trong danh sách người duyệt của bước này', 403, 'NOT_APPROVER')


def current_step(cursor, instance, lock=False):
    cursor.execute("SELECT a.seq, a.step_id, a.due_at, s.name, s.due_hours FROM approval_step a "
                   "JOIN workflow_step s ON s.id=a.step_id WHERE a.instance_id=%s ORDER BY a.seq"
                   + (" FOR UPDATE" if lock else ""), (instance['id'],))
    steps = cursor.fetchall()
    return next(s for s in steps if s['seq'] == instance['current_step']), len(steps)


def decide(cursor, instance, action, user_id, note=None, seq=None):
    """instance đã khóa và đang Pending. Trả (trạng thái hồ sơ, bước vừa quyết định, tổng số bước)."""
    step, total = current_step(cursor, instance, lock=True)
    if seq is not None and seq != step['seq']:
        raise ApprovalError('Chứng từ đã sang bước khác, hãy tải lại', 409)
    if action not in ('Approve', 'Reject', 'Return'):
        raise ApprovalError('Decision phải là Approve, Reject hoặc Return', 400)
    if action == 'Return' and instance['doc_type'] != 'PR':
        raise ApprovalError('Chỉ yêu cầu mua mới trả lại để sửa được', 400)
    if action != 'Approve' and not note:
        raise ApprovalError('Cần nhập lý do', 400)
    principal = principal_for(cursor, instance, step_approvers(cursor, step['step_id']), user_id)
    now = utc_now()
    cursor.execute("INSERT INTO approval_action (instance_id, seq, action, actor_user_id, principal_user_id, note, "
                   "created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                   (instance['id'], step['seq'], action, user_id, principal, note, now))
    if action == 'Approve' and step['seq'] < total:
        cursor.execute("UPDATE approval_instance SET current_step=%s WHERE id=%s", (step['seq'] + 1, instance['id']))
        cursor.execute("UPDATE approval_step a JOIN workflow_step s ON s.id=a.step_id "
                       "SET a.due_at = %s + INTERVAL s.due_hours HOUR WHERE a.instance_id=%s AND a.seq=%s",
                       (now, instance['id'], step['seq'] + 1))
        return 'Pending', step['seq'], total
    status = {'Approve': 'Approved', 'Reject': 'Rejected', 'Return': 'Returned'}[action]
    cursor.execute("UPDATE approval_instance SET status=%s, closed_at=%s WHERE id=%s", (status, now, instance['id']))
    return status, step['seq'], total


DOC_SQL = ("SELECT a.*, COALESCE(pr.code, po.code) AS code, u.username AS creator FROM approval_instance a "
           "LEFT JOIN purchase_requisition pr ON a.doc_type='PR' AND pr.id=a.doc_id "
           "LEFT JOIN purchase_order po ON a.doc_type='PO' AND po.id=a.doc_id "
           "LEFT JOIN app_user u ON u.id=a.created_by_user_id")


def view(cursor, row, user_id, now):
    step, total = current_step(cursor, row)
    approvers = step_approvers(cursor, step['step_id'])
    pending = row['status'] == 'Pending'
    can = False
    if pending:
        try:
            principal_for(cursor, row, approvers, user_id)
            can = True
        except ApprovalError:
            pass
    since = step['due_at'] - timedelta(hours=step['due_hours']) if step['due_at'] else None
    lines = []          # PR bị trả lại: người tạo cần thấy các dòng để sửa rồi trình lại
    if row['status'] == 'Returned' and row['created_by_user_id'] == user_id \
            and latest(cursor, row['doc_type'], row['doc_id'])['id'] == row['id']:
        cursor.execute("SELECT i.line_no AS LineNo, p.sku AS ProductID, i.quantity AS Quantity "
                       "FROM purchase_requisition_item i JOIN product p ON p.id=i.product_id "
                       "JOIN purchase_requisition r ON r.id=i.pr_id AND r.status='Draft' "
                       "WHERE i.pr_id=%s ORDER BY i.line_no", (row['doc_id'],))
        lines = cursor.fetchall()
    return {'ResubmitLines': lines, 'ApprovalID': row['id'], 'DocType': row['doc_type'], 'DocumentID': row['code'], 'Amount': row['amount'],
            'Status': row['status'], 'CreatedBy': row['creator'], 'StepNo': step['seq'], 'StepName': step['name'],
            'StepCount': total, 'Approvers': list(approvers.values()), 'CanDecide': can,
            'WaitingHours': int((now - since).total_seconds() // 3600) if pending and since else None,
            'Overdue': bool(pending and step['due_at'] and now > step['due_at'])}


def inbox(cursor, user_id):
    now = utc_now()
    cursor.execute(DOC_SQL + " WHERE a.status='Pending' ORDER BY a.id")
    pending = [view(cursor, r, user_id, now) for r in cursor.fetchall()]
    cursor.execute(DOC_SQL + " WHERE a.status<>'Pending' ORDER BY a.closed_at DESC, a.id DESC LIMIT 30")
    return {'Pending': pending, 'Recent': [view(cursor, r, user_id, now) for r in cursor.fetchall()]}


def history(cursor, instance_id):
    cursor.execute("SELECT x.seq AS StepNo, x.action AS Action, a.username AS Actor, p.username AS OnBehalfOf, "
                   "x.note AS Note, x.created_at AS At FROM approval_action x "
                   "JOIN app_user a ON a.id=x.actor_user_id JOIN app_user p ON p.id=x.principal_user_id "
                   "WHERE x.instance_id=%s ORDER BY x.id", (instance_id,))
    rows = cursor.fetchall()
    for r in rows:
        r['OnBehalfOf'] = None if r['OnBehalfOf'] == r['Actor'] else r['OnBehalfOf']
        r['At'] = r['At'].strftime('%Y-%m-%dT%H:%M:%SZ')
    return rows


# ── Ủy quyền ───────────────────────────────────────────────────────────────
def delegate(cursor, user_id, to_username, start, end, reason):
    known = admins(cursor)
    target = known.get(to_username)
    if not target or target == user_id:
        raise ApprovalError('Người nhận ủy quyền phải là một admin khác đang hoạt động', 400)
    try:
        start, end = date.fromisoformat(str(start)), date.fromisoformat(str(end))
    except ValueError:
        raise ApprovalError('Ngày ủy quyền không hợp lệ (YYYY-MM-DD)', 400)
    if end < start or end < date.today() or (end - start).days >= MAX_DELEGATION_DAYS:
        raise ApprovalError(f'Khoảng ủy quyền phải còn hiệu lực và không quá {MAX_DELEGATION_DAYS} ngày', 400)
    if not reason:
        raise ApprovalError('Cần nhập lý do ủy quyền', 400)
    cursor.execute("INSERT INTO approval_delegation (from_user_id, to_user_id, start_date, end_date, reason) "
                   "VALUES (%s, %s, %s, %s, %s)", (user_id, target, start, end, reason))
    return cursor.lastrowid


def revoke(cursor, delegation_id, user_id):
    cursor.execute("UPDATE approval_delegation SET revoked_at=%s WHERE id=%s AND from_user_id=%s "
                   "AND revoked_at IS NULL", (utc_now(), delegation_id, user_id))
    if not cursor.rowcount:
        raise ApprovalError('Không tìm thấy ủy quyền còn hiệu lực của bạn', 404)


def delegations(cursor, user_id):
    cursor.execute("SELECT d.id AS DelegationID, f.username AS FromUser, t.username AS ToUser, "
                   "d.start_date AS StartDate, d.end_date AS EndDate, d.reason AS Reason, "
                   "(d.from_user_id=%s) AS Mine FROM approval_delegation d "
                   "JOIN app_user f ON f.id=d.from_user_id JOIN app_user t ON t.id=d.to_user_id "
                   "WHERE d.revoked_at IS NULL AND d.end_date >= %s ORDER BY d.start_date, d.id",
                   (user_id, date.today()))
    rows = cursor.fetchall()
    for r in rows:
        r['Mine'] = bool(r['Mine'])
    return rows
