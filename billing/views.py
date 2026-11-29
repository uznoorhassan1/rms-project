from datetime import date, datetime
from decimal import Decimal
from django import forms
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max, Sum
from django.shortcuts import get_object_or_404, redirect, render
from core.models import Customer, OrderDetail, Orders, Payment, PaymentMethod
from staff.roles import get_role, role_required

ZERO = Decimal("0")


def paid_so_far(order_id):
    s = Payment.objects.filter(order_id=order_id, transactionstatus="Completed").aggregate(s=Sum("amountpaid"))["s"]
    return s or ZERO


def _me(request):
    return Customer.objects.filter(email__iexact=request.user.email).first()


class PayForm(forms.Form):
    method = forms.ModelChoiceField(PaymentMethod.objects.order_by("methodname"), label="Payment method")
    amount = forms.DecimalField(min_value=Decimal("0.01"), max_digits=10, decimal_places=2)
    tip = forms.DecimalField(min_value=ZERO, max_digits=8, decimal_places=2, required=False, initial=0)

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["method"].label_from_instance = lambda m: m.methodname


@role_required("manager", "waiter", "customer")
def bills(request):
    qs = Orders.objects.exclude(orderstatus="Cancelled").select_related("table").order_by("-order_id")
    if get_role(request.user) == "customer":
        qs = qs.filter(customer=_me(request))
    rows = []
    for o in qs[:40]:
        paid = paid_so_far(o.order_id)
        rows.append({"order": o, "paid": paid, "due": max((o.totalamount or ZERO) - paid, ZERO)})
    return render(request, "billing/bills.html", {"rows": rows})


@role_required("manager", "waiter", "customer")
def bill(request, order_id):
    order, role = get_object_or_404(Orders, pk=order_id), get_role(request.user)
    if role == "customer" and order.customer != _me(request):
        raise PermissionDenied                       # customers see only their own bills
    paid = paid_so_far(order_id)
    due = max((order.totalamount or ZERO) - paid, ZERO)
    staff = role in ("manager", "waiter")
    form = PayForm(request.POST or None, initial={"amount": due}) if staff else None
    if staff and request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        if due <= 0:
            form.add_error(None, "This bill is already fully paid.")
        elif d["amount"] > due:
            form.add_error("amount", f"Amount cannot exceed the remaining Rs {due}.")
        else:
            with transaction.atomic():
                pid = (Payment.objects.aggregate(m=Max("payment_id"))["m"] or 0) + 1
                Payment.objects.create(
                    payment_id=pid, order=order, paymentmethod=d["method"], paymentdate=date.today(),
                    paymenttime=datetime.now().strftime("%H:%M"), amountpaid=d["amount"],
                    tipamount=d["tip"] or ZERO, transactionstatus="Completed")
            return redirect("bill", order_id=order_id)
    return render(request, "billing/bill.html", {
        "order": order, "form": form, "paid": paid, "due": due,
        "lines": OrderDetail.objects.filter(order=order).select_related("menuitem"),
        "payments": Payment.objects.filter(order=order).select_related("paymentmethod").order_by("payment_id")})
