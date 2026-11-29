from datetime import date, datetime
from decimal import Decimal
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from core.models import Employee, MenuItem, OrderDetail, OrderType, Orders, RestaurantTable
from menu.views import active_discounts, price_after
from staff.roles import get_role, role_required

ITEM_STATUSES = ["Pending", "Preparing", "Served", "Cancelled"]  # = CHECK in your SQL
TAX = Decimal("0.16")


@role_required("manager", "waiter", "chef")
def board(request):
    """Open orders with their items. Chef/manager change item status here (kitchen screen)."""
    role = get_role(request.user)
    orders = list(Orders.objects.filter(orderstatus__in=["Pending", "In Progress"])
                  .select_related("table", "ordertype").order_by("order_id")[:30])
    by = {}
    for d in OrderDetail.objects.filter(order_id__in=[o.order_id for o in orders]).select_related("menuitem"):
        by.setdefault(d.order_id, []).append(d)
    return render(request, "orders/board.html", {
        "rows": [{"order": o, "lines": by.get(o.order_id, [])} for o in orders],
        "statuses": ITEM_STATUSES, "can_cook": role in ("manager", "chef"),
        "can_order": role in ("manager", "waiter")})


@role_required("manager", "waiter")
def new_order(request):
    emp = Employee.objects.filter(email__iexact=request.user.email).first()
    items = list(MenuItem.objects.filter(isavailable=1).select_related("category")
                 .order_by("category__displayorder", "name"))
    disc, error = active_discounts(), None
    if request.method == "POST":
        lines = []
        for i in items:                                   # only AVAILABLE items can be ordered
            q = request.POST.get(f"qty_{i.menuitem_id}", "0")
            if q.isdigit() and int(q) > 0:
                lines.append((i, int(q), price_after(i, disc)))
        otype = OrderType.objects.filter(pk=request.POST.get("ordertype") or 0).first()
        table = RestaurantTable.objects.filter(pk=request.POST.get("table") or 0).first()
        if emp is None:
            error = "Your account is not linked to an employee."
        elif otype is None:
            error = "Choose an order type."
        elif not lines:
            error = "Add at least one item."
        elif any(q > 50 for _, q, _ in lines):
            error = "Quantity per item cannot exceed 50."
        else:
            sub = sum(p * q for _, q, p in lines)
            off = sum((i.unitprice - p) * q for i, q, p in lines)
            tax = (sub * TAX).quantize(Decimal("0.01"))
            with transaction.atomic():
                oid = (Orders.objects.aggregate(m=Max("order_id"))["m"] or 0) + 1
                did = (OrderDetail.objects.aggregate(m=Max("orderdetail_id"))["m"] or 0) + 1
                Orders.objects.create(order_id=oid, table=table, employee=emp, ordertype=otype,
                                      orderdate=date.today(), ordertime=datetime.now().strftime("%H:%M"),
                                      orderstatus="Pending", totalamount=sub + tax, taxamount=tax,
                                      discountamount=off)
                for n, (i, q, p) in enumerate(lines):
                    OrderDetail.objects.create(orderdetail_id=did + n, order_id=oid, menuitem=i, quantity=q,
                                               unitprice=p, subtotalprice=p * q, itemstatus="Pending")
                if table:
                    table.status = "Occupied"
                    table.save(update_fields=["status"])
            return redirect("orders")
    return render(request, "orders/new.html", {
        "items": items, "types": OrderType.objects.all(),
        "tables": RestaurantTable.objects.order_by("tablenumber"), "error": error})


def sync_order(order_id):
    """Order status follows its items: all served -> Completed, any started -> In Progress."""
    live = [d.itemstatus for d in OrderDetail.objects.filter(order_id=order_id) if d.itemstatus != "Cancelled"]
    if not live:
        new = "Cancelled"
    elif all(s == "Served" for s in live):
        new = "Completed"
    elif any(s in ("Preparing", "Served") for s in live):
        new = "In Progress"
    else:
        new = "Pending"
    Orders.objects.filter(pk=order_id).update(orderstatus=new)


@require_POST
@role_required("manager", "chef")
def set_item_status(request, pk):
    line, new = get_object_or_404(OrderDetail, pk=pk), request.POST.get("status")
    if new not in ITEM_STATUSES:
        return HttpResponseBadRequest("Bad status")
    with transaction.atomic():
        line.itemstatus = new
        line.save(update_fields=["itemstatus"])
        sync_order(line.order_id)
    return redirect("orders")
