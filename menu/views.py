from datetime import date
from decimal import Decimal
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from core.models import Category, MenuDiscount, MenuItem
from staff.roles import get_role, role_required


def active_discounts():
    """{menuitem_id: discount} for discounts that are active today."""
    today = date.today()
    return {d.menuitem_id: d for d in MenuDiscount.objects.filter(
        isactive=1, startdate__lte=today, enddate__gte=today)}


def price_after(item, disc):
    d = disc.get(item.menuitem_id)
    return (item.unitprice * (1 - d.percentage / 100)).quantize(Decimal("0.01")) if d else item.unitprice


@role_required("manager", "waiter", "chef", "customer")
def menu(request):
    role, cat = get_role(request.user), request.GET.get("category")
    items = MenuItem.objects.select_related("category").order_by("category__displayorder", "name")
    if cat and cat.isdigit():
        items = items.filter(category_id=int(cat))
    disc = active_discounts()
    rows = [{"item": i, "discount": disc.get(i.menuitem_id), "price": price_after(i, disc)} for i in items]
    return render(request, "menu/menu.html", {
        "rows": rows, "categories": Category.objects.order_by("displayorder"), "cat": cat or "",
        "can_edit": role in ("manager", "chef")})


@require_POST
@role_required("manager", "chef")
def set_available(request, pk):
    item, value = get_object_or_404(MenuItem, pk=pk), request.POST.get("available")
    if value not in ("Available", "Unavailable"):
        return HttpResponseBadRequest("Bad value")
    item.isavailable = 1 if value == "Available" else 0
    item.save(update_fields=["isavailable"])
    return redirect("menu")
