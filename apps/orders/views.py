from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render

from apps.cart.cart import Cart
from apps.catalog.models import Product

from . import payments
from .emails import send_order_confirmation
from .forms import CheckoutForm
from .models import (
    CITY_PROVINCES, SHIPPING_DETAILS, Order, OrderItem, PaymentMethod, ShippingMethod, shipping_cost,
    shipping_methods_for,
)


class OutOfStock(Exception):
    """Otra compra se llevó las unidades entre la validación y el descuento."""


class PaymentDeclined(Exception):
    pass


def _initial_from_user(user):
    initial = {"full_name": user.get_full_name(), "email": user.email}
    profile = getattr(user, "profile", None)
    if profile:
        for field in ("phone", "province", "district", "address", "reference"):
            initial[field] = getattr(profile, field)
    return initial


def _shipping_options(subtotal):
    return [
        {
            "value": method.value,
            "label": method.label,
            "eta": SHIPPING_DETAILS[method]["eta"],
            "cost": shipping_cost(method, subtotal),
            "free_from": SHIPPING_DETAILS[method]["free_from"],
        }
        for method in ShippingMethod
    ]


PAYMENT_HINTS = {
    PaymentMethod.TARJETA: "Visa o Mastercard. Se cobra al confirmar.",
    PaymentMethod.YAPPY: "Se cobra al confirmar desde tu cuenta Yappy.",
    PaymentMethod.ACH: "Te enviamos los datos de la cuenta. El pedido se prepara al recibir la transferencia.",
    PaymentMethod.CONTRA_ENTREGA: "Efectivo o tarjeta al recibir. Solo envío en Ciudad de Panamá.",
}


def _place_order(request, form, cart):
    """Reserva el stock, cobra y guarda el pedido en una sola transacción."""
    with transaction.atomic():
        order = form.save(commit=False)
        order.user = request.user
        order.subtotal = cart.subtotal
        order.discount = cart.discount
        order.coupon_code = cart.coupon.code if cart.discount else ""
        order.shipping_cost = shipping_cost(order.shipping_method, cart.total)
        order.total = cart.total + order.shipping_cost
        order.save()
        for line in cart.lines:
            # Descuento condicional: si otra compra ya se llevó las unidades, no se actualiza ninguna fila.
            if not Product.objects.filter(pk=line.product.pk, stock__gte=line.quantity).update(stock=F("stock") - line.quantity):
                raise OutOfStock
            OrderItem.objects.create(
                order=order, product=line.product, product_name=str(line.product),
                unit_price=line.unit_price, quantity=line.quantity,
            )
        result = form.charge()
        if not result.approved:
            raise PaymentDeclined(result.message)
        if order.payment_method in (PaymentMethod.TARJETA, PaymentMethod.YAPPY):
            order.status = Order.Status.PAGADO
        order.payment_reference = result.reference
        order.save(update_fields=["status", "payment_reference"])
    return order


@login_required
def checkout(request):
    cart = Cart(request)
    if not cart.lines:
        messages.info(request, "Tu carrito está vacío. Agrega un perfume para continuar.")
        return redirect("cart:detail")

    form = CheckoutForm(request.POST or None, initial=_initial_from_user(request.user))
    if request.method == "POST" and form.is_valid():
        short = [l for l in cart.lines if l.product.stock < l.quantity]
        try:
            if short:
                raise OutOfStock
            order = _place_order(request, form, cart)
        except OutOfStock:
            for line in cart.lines:
                fresh = Product.objects.get(pk=line.product.pk)
                if fresh.stock < line.quantity:
                    cart.set(fresh, fresh.stock)
            messages.error(request, "Algunos productos cambiaron de disponibilidad. Ajustamos las cantidades; revisa tu carrito.")
            return redirect("cart:detail")
        except PaymentDeclined as declined:
            form.add_error("payment_method", f"{declined} No se hizo ningún cargo; prueba con otro medio de pago.")
        else:
            profile = getattr(request.user, "profile", None)
            if profile and not profile.address and order.address:
                for field in ("phone", "province", "district", "address", "reference"):
                    setattr(profile, field, form.cleaned_data[field])
                profile.save()
            cart.clear()
            if not send_order_confirmation(order, request):
                messages.warning(request, "Tu pedido quedó registrado, pero no pudimos enviar el comprobante por correo. Puedes verlo en tu perfil.")
            return redirect("orders:confirmation", order_id=order.pk)

    province = form["province"].value()
    shipping_value = form["shipping_method"].value() or shipping_methods_for(province)[0]
    payment_value = form["payment_method"].value() or PaymentMethod.TARJETA
    return render(
        request,
        "orders/checkout.html",
        {
            "form": form,
            "cart": cart,
            "shipping_options": _shipping_options(cart.total),
            "shipping_value": shipping_value,
            "city_provinces": " ".join(sorted(CITY_PROVINCES)),
            "payment_options": [
                {"value": m.value, "label": m.label, "hint": PAYMENT_HINTS[m]} for m in PaymentMethod
            ],
            "payment_value": payment_value,
            "test_cards": {"ok": payments.TEST_CARD_OK, "declined": payments.TEST_CARD_DECLINED, "yappy_declined": payments.TEST_YAPPY_DECLINED},
            "initial_shipping_cost": shipping_cost(shipping_value, cart.total),
            "initial_total": cart.total + shipping_cost(shipping_value, cart.total),
        },
    )


@login_required
def confirmation(request, order_id):
    order = get_object_or_404(Order.objects.prefetch_related("items"), pk=order_id, user=request.user)
    return render(request, "orders/confirmation.html", {"order": order})
