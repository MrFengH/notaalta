from django import forms
from django.utils import timezone

from apps.core.forms import StyledFormMixin

from . import payments
from .models import PROVINCES, Order, PaymentMethod, ShippingMethod, shipping_methods_for

ADDRESS_FIELDS = ("district", "address")


class CheckoutForm(StyledFormMixin, forms.ModelForm):
    shipping_method = forms.ChoiceField(
        label="Método de envío", choices=ShippingMethod.choices, widget=forms.RadioSelect,
    )
    payment_method = forms.ChoiceField(
        label="Método de pago", choices=PaymentMethod.choices, widget=forms.RadioSelect,
        initial=PaymentMethod.TARJETA,
    )
    # Datos de la pasarela simulada: se validan y se descartan, nunca se guardan.
    card_number = forms.CharField(
        label="Número de tarjeta", required=False, max_length=23,
        widget=forms.TextInput(attrs={"autocomplete": "cc-number", "inputmode": "numeric", "placeholder": "1234 5678 9012 3456"}),
    )
    card_name = forms.CharField(
        label="Nombre en la tarjeta", required=False, max_length=80,
        widget=forms.TextInput(attrs={"autocomplete": "cc-name"}),
    )
    card_expiry = forms.CharField(
        label="Vencimiento", required=False, max_length=7,
        widget=forms.TextInput(attrs={"autocomplete": "cc-exp", "inputmode": "numeric", "placeholder": "MM/AA"}),
    )
    card_cvc = forms.CharField(
        label="CVC", required=False, max_length=4,
        widget=forms.TextInput(attrs={"autocomplete": "cc-csc", "inputmode": "numeric", "placeholder": "123"}),
    )
    yappy_phone = forms.CharField(
        label="Celular registrado en Yappy", required=False, max_length=15,
        widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel", "placeholder": "6123-4567"}),
    )

    class Meta:
        model = Order
        fields = [
            "full_name", "email", "phone",
            "province", "district", "address", "reference",
            "shipping_method", "payment_method",
        ]
        labels = {
            "full_name": "Nombre completo",
            "email": "Correo electrónico",
            "phone": "Teléfono celular",
            "province": "Provincia",
            "district": "Distrito o corregimiento",
            "address": "Dirección",
            "reference": "Punto de referencia (opcional)",
        }
        help_texts = {
            "email": "Te enviaremos la confirmación y el seguimiento del pedido.",
            "phone": "El repartidor te llamará a este número.",
        }
        widgets = {
            "full_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel", "placeholder": "6123-4567"}),
            "district": forms.TextInput(attrs={"autocomplete": "address-level2", "placeholder": "Ej.: San Francisco"}),
            "address": forms.TextInput(attrs={"autocomplete": "street-address", "placeholder": "Calle, edificio, apartamento"}),
            "reference": forms.TextInput(attrs={"placeholder": "Ej.: frente al parque, portón verde"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["province"].choices = [("", "Selecciona una provincia")] + list(self.fields["province"].choices)[1:]
        self.fields["province"].widget.attrs["autocomplete"] = "address-level1"
        # Con retiro en tienda no hace falta dirección: se exige en clean() solo si hay entrega.
        for name in ADDRESS_FIELDS:
            self.fields[name].required = False
        # Obligatorios según el envío o el pago elegido: se marcan con * aunque se validen en clean()
        for name in ADDRESS_FIELDS + ("card_number", "card_name", "card_expiry", "card_cvc", "yappy_phone"):
            self.fields[name].show_required = True

    def clean_phone(self):
        phone = self.cleaned_data["phone"]
        if len(payments.digits(phone)) < 7:
            raise forms.ValidationError("Escribe un teléfono de al menos 7 dígitos, por ejemplo 6123-4567.")
        return phone

    def clean(self):
        data = super().clean()
        province, shipping = data.get("province"), data.get("shipping_method")
        if province and shipping and shipping not in shipping_methods_for(province):
            allowed = " o ".join(f"«{m.label}»" for m in shipping_methods_for(province))
            self.add_error("shipping_method", f"Para {dict(PROVINCES)[province]} elige {allowed}.")
        if shipping and shipping != ShippingMethod.RETIRO:
            for name in ADDRESS_FIELDS:
                if not data.get(name):
                    self.add_error(name, "Completa este dato para la entrega.")
        else:
            for name in ADDRESS_FIELDS + ("reference",):
                data[name] = ""
        if data.get("payment_method") == PaymentMethod.CONTRA_ENTREGA and shipping != ShippingMethod.CIUDAD:
            self.add_error(
                "payment_method",
                "El pago contra entrega solo está disponible con envío en Ciudad de Panamá. Elige otro método de pago.",
            )
        if data.get("payment_method") == PaymentMethod.TARJETA:
            self._clean_card(data)
        elif data.get("payment_method") == PaymentMethod.YAPPY:
            if len(payments.digits(data.get("yappy_phone"))) != 8:
                self.add_error("yappy_phone", "Escribe tu celular de 8 dígitos, por ejemplo 6123-4567.")
        return data

    def _clean_card(self, data):
        number = payments.digits(data.get("card_number"))
        if not 13 <= len(number) <= 19 or not payments.luhn_ok(number):
            self.add_error("card_number", "Revisa el número de la tarjeta.")
        if not data.get("card_name", "").strip():
            self.add_error("card_name", "Escribe el nombre como aparece en la tarjeta.")
        exp = payments.digits(data.get("card_expiry"))
        today = timezone.localdate()
        if len(exp) != 4 or not 1 <= int(exp[:2]) <= 12:
            self.add_error("card_expiry", "Usa el formato MM/AA, por ejemplo 08/29.")
        elif (2000 + int(exp[2:]), int(exp[:2])) < (today.year, today.month):
            self.add_error("card_expiry", "La tarjeta está vencida.")
        if len(payments.digits(data.get("card_cvc"))) not in (3, 4):
            self.add_error("card_cvc", "El CVC tiene 3 o 4 dígitos.")

    def charge(self):
        """Cobra con la pasarela simulada. Devuelve un payments.Result (aprobado o rechazado)."""
        method = self.cleaned_data["payment_method"]
        if method == PaymentMethod.TARJETA:
            return payments.charge_card(self.cleaned_data["card_number"])
        if method == PaymentMethod.YAPPY:
            return payments.charge_yappy(self.cleaned_data["yappy_phone"])
        return payments.Result(True)  # ACH y contra entrega quedan pendientes, sin cobro inmediato


class OrderStatusForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Order
        fields = ["status", "notes"]
        labels = {"status": "Estado del pedido", "notes": "Notas internas"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}
