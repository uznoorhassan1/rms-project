from datetime import date
from django import forms
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from core.models import Customer, Reservation, RestaurantTable
from staff.roles import get_role, role_required

STATUSES = ["Pending", "Confirmed", "Completed", "Cancelled", "No-Show"]  # = CHECK in your SQL
ACTIVE = ["Pending", "Confirmed"]  # statuses that still hold the table


class BookingForm(forms.Form):
    customer = forms.ModelChoiceField(Customer.objects.order_by("firstname"), required=False)  # staff only
    table = forms.ModelChoiceField(RestaurantTable.objects.order_by("tablenumber"))
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}))
    guests = forms.IntegerField(min_value=1)
    requests = forms.CharField(max_length=200, required=False, label="Special requests")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["table"].label_from_instance = lambda t: f"Table {t.tablenumber} ({t.capacity} seats)"
        self.fields["customer"].label_from_instance = lambda c: f"{c.firstname} {c.lastname}"

    def clean(self):
        d = super().clean()
        if d.get("date") and d["date"] < date.today():
            raise forms.ValidationError("The date cannot be in the past.")
        t, g = d.get("table"), d.get("guests")
        if t and g and g > t.capacity:
            raise forms.ValidationError(f"Table {t.tablenumber} seats only {t.capacity}.")
        if t and d.get("date") and d.get("time"):
            if Reservation.objects.filter(table=t, reservationdate=d["date"],
                                          reservationtime=d["time"].strftime("%H:%M"), status__in=ACTIVE).exists():
                raise forms.ValidationError("That table is already booked at that time.")
        return d


def _me(request):
    return Customer.objects.filter(email__iexact=request.user.email).first()


@role_required("waiter", "manager", "customer")
def reservations(request):
    role = get_role(request.user)
    me = _me(request) if role == "customer" else None
    form = BookingForm(request.POST or None)
    if me:
        del form.fields["customer"]          # customers always book for themselves
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        who = me or d.get("customer")
        if who is None:
            form.add_error("customer", "Choose a customer.")
        else:
            with transaction.atomic():
                nid = (Reservation.objects.aggregate(m=Max("reservation_id"))["m"] or 0) + 1
                Reservation.objects.create(
                    reservation_id=nid, customer=who, table=d["table"], reservationdate=d["date"],
                    reservationtime=d["time"].strftime("%H:%M"), numberofpeople=d["guests"],
                    specialrequests=d["requests"] or None, status="Pending", createdat=timezone.now())
            return redirect("reservations")
    rows = Reservation.objects.select_related("customer", "table").order_by("-reservationdate", "-reservationtime")
    if me:
        rows = rows.filter(customer=me)
    return render(request, "floor/reservations.html",
                  {"form": form, "rows": rows[:100], "role": role, "statuses": STATUSES, "active": ACTIVE})


@require_POST
@role_required("waiter", "manager", "customer")
def set_status(request, pk):
    res, new = get_object_or_404(Reservation, pk=pk), request.POST.get("status")
    if new not in STATUSES:
        return HttpResponseBadRequest("Bad status")
    if get_role(request.user) == "customer" and (res.customer != _me(request) or new != "Cancelled"):
        raise PermissionDenied              # a customer may only cancel their own booking
    res.status = new
    res.save(update_fields=["status"])
    return redirect("reservations")
