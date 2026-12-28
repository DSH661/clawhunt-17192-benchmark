from django.urls import path

from apps.accounts import views as accounts
from apps.auditlog import views as auditlog
from apps.ops import views as ops
from apps.shop import views as shop
from apps.support import views as support

handler500 = "apps.ops.views.server_error"

urlpatterns = [
    path("healthz", ops.healthz, name="healthz"),
    path("readyz", ops.readyz, name="readyz"),
    path("api/ops/boom", ops.boom, name="ops-boom"),
    # cookie/session pages
    path("account/login", accounts.account_login_view, name="account-login"),
    path("account/password", accounts.account_password_view, name="account-password"),
    path("tickets/<int:tid>", support.ticket_page, name="ticket-page"),
    # JSON API (DRF)
    path("api/auth/register", accounts.RegisterView.as_view(), name="auth-register"),
    path("api/auth/login", accounts.LoginView.as_view(), name="auth-login"),
    path("api/auth/logout", accounts.LogoutView.as_view(), name="auth-logout"),
    path("api/me", accounts.MeView.as_view(), name="me"),
    path("api/me/export", accounts.ExportMeView.as_view(), name="me-export"),
    path("api/me/delete", accounts.DeleteMeView.as_view(), name="me-delete"),
    path("api/me/password", accounts.ChangePasswordView.as_view(), name="me-password"),
    path("api/members/<int:mid>", accounts.MemberDetailView.as_view(), name="member-detail"),
    path("api/admin/members", accounts.AdminMembersView.as_view(), name="admin-members"),
    path("api/addresses", shop.AddressListView.as_view(), name="addresses"),
    path("api/addresses/<int:aid>", shop.AddressDetailView.as_view(), name="address-detail"),
    path("api/orders", shop.OrderListView.as_view(), name="orders"),
    path("api/orders/<int:oid>", shop.OrderDetailView.as_view(), name="order-detail"),
    path("api/orders/<int:oid>/cancel", shop.OrderCancelView.as_view(), name="order-cancel"),
    path("api/coupons/<str:code>", shop.CouponDetailView.as_view(), name="coupon-detail"),
    path("api/refunds", shop.RefundCreateView.as_view(), name="refund-create"),
    path("api/refunds/<int:rid>/approve", shop.RefundApproveView.as_view(), name="refund-approve"),
    path("api/refunds/<int:rid>/pay", shop.RefundPayView.as_view(), name="refund-pay"),
    path("api/admin/orders/<int:oid>/price", shop.AdminOrderPriceView.as_view(), name="admin-order-price"),
    path("api/admin/audit/<int:aid>", auditlog.AdminAuditEntryView.as_view(), name="admin-audit-entry"),
    path("api/admin/audit/verify", auditlog.AdminAuditVerifyView.as_view(), name="admin-audit-verify"),
    path("api/tickets", support.TicketListView.as_view(), name="tickets"),
    path("api/tickets/search", support.TicketSearchView.as_view(), name="ticket-search"),
    path("api/tickets/<int:tid>", support.TicketDetailView.as_view(), name="ticket-detail"),
    path("api/tickets/<int:tid>/notes", support.TicketNoteCreateView.as_view(), name="ticket-notes"),
    path("api/tickets/<int:tid>/attachments", support.TicketUploadView.as_view(), name="ticket-attachments"),
    path("api/attachments/<int:att_id>/download", support.AttachmentDownloadView.as_view(), name="attachment-download"),
]
