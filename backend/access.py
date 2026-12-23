"""Chặn mặc định: mỗi endpoint phải khai báo vai trò được gọi.

Endpoint không có trong bảng bị 403 với mọi người, kể cả admin. Bảng này chỉ là cổng ngoài;
kiểm tra sở hữu dữ liệu (tổ chức/khách nào) vẫn nằm trong từng handler.
Thêm loại tài khoản mới (vd. nhà cung cấp) phải khai báo tường minh, không kế thừa quyền có sẵn.
"""

ADMIN = 'admin'
ORG_MANAGER = 'org_manager'
ORG_STAFF = 'org_staff'
CUSTOMER = 'customer'
SUPPLIER = 'supplier'

KNOWN_ROLES = frozenset({ADMIN, ORG_MANAGER, ORG_STAFF, CUSTOMER, SUPPLIER})

# Liệt kê tường minh: nhà cung cấp là người ngoài, không được hưởng nhóm này
_EVERYONE = frozenset({ADMIN, ORG_MANAGER, ORG_STAFF, CUSTOMER})
_ORG = frozenset({ORG_MANAGER, ORG_STAFF})

_ADMIN_ONLY = (
    'get_audit_logs', 'admin_list_users', 'admin_create_user', 'admin_update_user',
    'get_organizations', 'add_organization',
    'convert_customer_purchase_request',
    'get_suppliers', 'add_supplier', 'update_supplier', 'delete_supplier',
    'add_product', 'update_product', 'delete_product',
    'get_warehouses', 'add_warehouse', 'update_warehouse', 'delete_warehouse',
    'add_inventory', 'update_inventory', 'delete_inventory', 'adjust_inventory',
    'get_inventory_transactions',
    'get_customers', 'add_customer', 'delete_customer',
    'update_order', 'delete_order',
    'get_purchase_requisitions', 'add_purchase_requisition', 'update_purchase_requisition_status',
    'get_purchase_orders', 'add_purchase_order', 'get_purchase_order_receipts',
    'create_goods_receipt', 'receive_purchase_order', 'update_purchase_order_status',
    'update_po_expected_date', 'get_po_expected_date_history', 'close_purchase_order_short',
    'get_product_atp', 'get_order_atp', 'create_order_promise', 'recompute_promises',
    'create_shortage_requisition',
    'update_return_status', 'receive_return_order',
    'get_stocktake_sessions', 'create_stocktake_session', 'get_stocktake_session',
    'update_stocktake_items', 'complete_stocktake_session',
    'get_dashboard_summary',
    'get_po_supplier_responses', 'decide_po_date_proposal',
    'get_rfqs', 'add_rfq', 'get_rfq', 'publish_rfq', 'close_rfq', 'cancel_rfq', 'award_rfq',
    'create_shipment', 'update_shipment_status', 'close_order_short',
    'get_locations', 'create_location', 'update_location', 'create_bin_transfer',
    'set_product_tracking', 'get_lots', 'trace_lot', 'write_off_lot',
    'get_receivables', 'add_payment', 'void_payment', 'get_demand', 'get_lost_demand', 'get_lead_times',
    'get_supplier_performance', 'get_supplier_prices',
    'get_replenishment', 'get_replenishment_decisions', 'put_replenishment_policy', 'post_replenishment_decision',
    'get_workflows', 'publish_workflow', 'disable_workflow', 'get_approvals', 'get_approval', 'decide_approval',
    'resubmit_purchase_requisition', 'get_delegations', 'add_delegation', 'revoke_delegation',
    'get_payment_transactions', 'reconcile_payment',
    'get_work_centers', 'add_work_center', 'update_work_center', 'get_recipes', 'put_recipe', 'delete_recipe',
    'get_ctp', 'get_production_orders', 'add_production_order', 'complete_production_order',
    'cancel_production_order', 'reschedule_production_order',
)

_SIGNED_IN = ('auth_me', 'auth_logout', 'auth_change_password')

_SUPPLIER_ONLY = (
    'supplier_me', 'supplier_list_purchase_orders', 'supplier_get_purchase_order',
    'supplier_respond_purchase_order', 'supplier_propose_date',
    'supplier_list_rfqs', 'supplier_get_rfq', 'supplier_submit_quote',
)

_FOR_EVERYONE = (
    'get_products', 'get_inventory',
    'get_customer_purchase_requests', 'get_customer_purchase_request',
    'update_customer_purchase_request_status',
    'get_orders', 'get_order', 'add_order', 'update_order_status', 'get_order_promise',
    'get_order_shipments',
    'get_returns', 'add_return_order',
    'get_order_payment', 'get_payment_result',       # handler tự lọc theo khách sở hữu
)

ENDPOINT_ROLES = {
    **{name: frozenset({ADMIN}) for name in _ADMIN_ONLY},
    **{name: _EVERYONE for name in _FOR_EVERYONE},
    **{name: KNOWN_ROLES for name in _SIGNED_IN},
    **{name: frozenset({SUPPLIER}) for name in _SUPPLIER_ONLY},
    'get_my_organization': _ORG,
    'get_org_members': _ORG,
    'get_org_dashboard': _ORG,
    'add_org_member': frozenset({ORG_MANAGER}),
    'update_org_member': frozenset({ORG_MANAGER}),
    'update_organization': frozenset({ADMIN, ORG_MANAGER}),
    'add_customer_purchase_request': _ORG | {CUSTOMER},
    'start_order_payment': _ORG | {CUSTOMER},
    'update_customer': frozenset({ADMIN, ORG_MANAGER, CUSTOMER}),
}


def is_allowed(endpoint, role):
    return role in ENDPOINT_ROLES.get(endpoint, ())
