import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_order_confirmation(order, request):
    """Envía el comprobante del pedido. Devuelve False si el correo no salió (el pedido ya está guardado)."""
    context = {
        "order": order,
        "STORE": settings.STORE,
        "order_url": request.build_absolute_uri(order.get_absolute_url()),
    }
    message = EmailMultiAlternatives(
        subject=f"Comprobante de tu pedido {order.number} · {settings.STORE['name']}",
        body=render_to_string("emails/order_confirmation.txt", context),
        to=[order.email],
    )
    message.attach_alternative(render_to_string("emails/order_confirmation.html", context), "text/html")
    try:
        message.send()
    except Exception:
        logger.exception("No se pudo enviar el comprobante del pedido %s", order.number)
        return False
    return True
