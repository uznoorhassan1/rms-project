from datetime import date
from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Sum
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from core.models import (Employee, InventoryItem, OrderDetail, Orders, Reservation,
                         RestaurantTable, ShiftSchedule)
from .roles import get_role, role_required

LANDING = {"manager": "dashboard", "waiter": "reservations", "chef": "orders", "customer": "reservations"}


@login_required
def home(request):
    """Send each role to its own first screen."""
    role = get_role(request.user)
    if role in LANDING:
        return redirect(LANDING[role])
    return render(request, "home.html", {"role": role})


def _daily_sales(n=7):
    return list(Orders.objects.exclude(orderstatus="Cancelled").values("orderdate")
                .annotate(total=Sum("totalamount"), orders=Count("order_id")).order_by("-orderdate")[:n])


def _bars(rows, key):
    top = max([r[key] for r in rows] or [1]) or 1
    for r in rows:
        r["pct"] = round(float(r[key]) / float(top) * 100)
    return rows


@role_required("manager")
def dashboard(request):
    sales = _daily_sales()
    low = [i for i in InventoryItem.objects.order_by("itemname")
           if (i.quantityinstock or 0) <= (i.reorderthreshold or 0)]
    upcoming = (Reservation.objects.filter(reservationdate__gte=date.today(), status__in=["Pending", "Confirmed"])
                .select_related("customer", "table").order_by("reservationdate", "reservationtime")[:6])
    return render(request, "pages/dashboard.html", {
        "open_orders": Orders.objects.filter(orderstatus__in=["Pending", "In Progress"]).count(),
        "occupied": RestaurantTable.objects.filter(status="Occupied").count(),
        "tables": RestaurantTable.objects.count(),
        "sales": sum(s["total"] or 0 for s in sales), "sales_days": len(sales),
        "low": low[:8], "low_count": len(low), "upcoming": upcoming})


@role_required("manager")
def staff_page(request):
    return render(request, "pages/staff.html", {
        "employees": Employee.objects.select_related("role").order_by("employee_id")[:60],
        "shifts": ShiftSchedule.objects.select_related("employee").order_by("-shiftdate", "starttime")[:30]})


@require_POST
@role_required("manager")
def set_active(request, pk):
    emp, value = get_object_or_404(Employee, pk=pk), request.POST.get("active")
    if value not in ("Active", "Inactive"):
        return HttpResponseBadRequest("Bad value")
    if emp.email.lower() == request.user.email.lower() and value == "Inactive":
        return HttpResponseBadRequest("You cannot deactivate your own account.")
    emp.isactive = 1 if value == "Active" else 0
    emp.save(update_fields=["isactive"])
    return redirect("staff_page")


def _hours(start, end):
    try:
        (sh, sm), (eh, em) = [map(int, t.split(":")) for t in (start, end)]
    except (AttributeError, ValueError):
        return 0
    return ((eh * 60 + em) - (sh * 60 + sm)) % 1440 / 60


@role_required("manager")
def reports(request):
    daily = _bars([{"label": str(r["orderdate"]), "value": r["total"] or 0, "note": f"{r['orders']} orders"}
                   for r in _daily_sales()], "value")
    best = _bars([{"label": r["name"], "value": r["qty"], "note": ""} for r in
                  OrderDetail.objects.exclude(itemstatus="Cancelled").values(name=F("menuitem__name"))
                  .annotate(qty=Sum("quantity")).order_by("-qty")[:5]], "value")
    tables = _bars([{"label": f"Table {r['num']}", "value": r["n"], "note": ""} for r in
                    Orders.objects.exclude(table=None).values(num=F("table__tablenumber"))
                    .annotate(n=Count("order_id")).order_by("-n")[:5]], "value")
    hours = {}
    for s in ShiftSchedule.objects.select_related("employee"):
        name = f"{s.employee.firstname} {s.employee.lastname}"
        hours[name] = hours.get(name, 0) + _hours(s.starttime, s.endtime)
    staff = _bars([{"label": k, "value": round(v, 1), "note": "hours"}
                   for k, v in sorted(hours.items(), key=lambda kv: -kv[1])[:5]], "value")
    return render(request, "pages/reports.html", {"reports": [
        ("Daily sales (latest 7 days with orders)", daily, "Rs "), ("Best-selling items (units)", best, ""),
        ("Busiest tables (orders)", tables, ""), ("Staff hours (all scheduled shifts)", staff, "")]})
