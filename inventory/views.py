from datetime import date
from decimal import Decimal
from django import forms
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from core.models import Employee, InventoryItem, PurchaseOrder, PurchaseOrderDetail, Supplier
from staff.roles import get_role, role_required

PO_STATUSES = ["Pending", "In Transit", "Delivered", "Cancelled"]  # = CHECK in your SQL


def stock_status(item):
    """Calculated, not stored: compares stock with the reorder threshold."""
    q, t = item.quantityinstock or 0, item.reorderthreshold or 0
    return "Reorder" if q <= t else "Low" if q <= t * Decimal("1.5") else "OK"


class POForm(forms.Form):
    supplier = forms.ModelChoiceField(Supplier.objects.order_by("companyname"))
    item = forms.ModelChoiceField(InventoryItem.objects.order_by("itemname"), label="Ingredient")
    quantity = forms.DecimalField(min_value=Decimal("0.01"), max_digits=8, decimal_places=2)
    unit_price = forms.DecimalField(min_value=Decimal("0.01"), max_digits=8, decimal_places=2)
    expected_delivery = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["supplier"].label_from_instance = lambda s: s.companyname
        self.fields["item"].label_from_instance = lambda i: f"{i.itemname} ({i.unitofmeasure})"

    def clean_expected_delivery(self):
        d = self.cleaned_data["expected_delivery"]
        if d < date.today():
            raise forms.ValidationError("Expected delivery cannot be in the past.")
        return d


@role_required("manager", "chef")
def stock(request):
    is_mgr = get_role(request.user) == "manager"
    form = POForm(request.POST or None) if is_mgr else None
    if is_mgr and request.method == "POST" and form.is_valid():
        emp = Employee.objects.filter(email__iexact=request.user.email).first()
        if emp is None:
            form.add_error(None, "Your account is not linked to an employee.")
        else:
            d = form.cleaned_data
            with transaction.atomic():
                pid = (PurchaseOrder.objects.aggregate(m=Max("purchaseorder_id"))["m"] or 0) + 1
                lid = (PurchaseOrderDetail.objects.aggregate(m=Max("podetail_id"))["m"] or 0) + 1
                PurchaseOrder.objects.create(
                    purchaseorder_id=pid, supplier=d["supplier"], employee=emp, orderdate=date.today(),
                    expecteddelivery=d["expected_delivery"], status="Pending",
                    totalcost=(d["quantity"] * d["unit_price"]).quantize(Decimal("0.01")))
                PurchaseOrderDetail.objects.create(
                    podetail_id=lid, purchaseorder_id=pid, inventoryitem=d["item"],
                    quantityordered=d["quantity"], unitprice=d["unit_price"])
            return redirect("stock")
    return render(request, "inventory/stock.html", {
        "items": [(i, stock_status(i)) for i in InventoryItem.objects.order_by("itemname")],
        "pos": PurchaseOrder.objects.select_related("supplier").order_by("-purchaseorder_id")[:30],
        "form": form, "is_mgr": is_mgr, "statuses": PO_STATUSES})


@require_POST
@role_required("manager")
def set_po_status(request, pk):
    po, new = get_object_or_404(PurchaseOrder, pk=pk), request.POST.get("status")
    if new not in PO_STATUSES:
        return HttpResponseBadRequest("Bad status")
    if po.status in ("Delivered", "Cancelled") and new != po.status:
        return HttpResponseBadRequest("A finished purchase order cannot be changed.")
    with transaction.atomic():
        if new == "Delivered" and po.status != "Delivered":      # receiving adds the stock
            for ln in PurchaseOrderDetail.objects.filter(purchaseorder=po):
                it = InventoryItem.objects.select_for_update().get(pk=ln.inventoryitem_id)
                it.quantityinstock = (it.quantityinstock or 0) + (ln.quantityordered or 0)
                it.lastrestockdate = date.today()
                it.save(update_fields=["quantityinstock", "lastrestockdate"])
        po.status = new
        po.save(update_fields=["status"])
    return redirect("stock")
