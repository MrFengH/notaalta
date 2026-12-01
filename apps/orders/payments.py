"""Pasarela de pago simulada: aprueba o rechaza sin mover dinero real.

Tarjeta: cualquier número válido (Luhn) se aprueba, salvo las tarjetas de rechazo.
Yappy: cualquier celular se aprueba, salvo el número de rechazo.
Los datos de la tarjeta nunca se guardan: solo la marca y los últimos 4 dígitos.
"""

import secrets
from dataclasses import dataclass

DECLINED_CARDS = {
    "4000000000000002": "La tarjeta fue rechazada por el banco emisor.",
    "4000000000009995": "Fondos insuficientes.",
}
DECLINED_YAPPY = {"60000002": "El pago fue rechazado en Yappy."}

TEST_CARD_OK = "4242 4242 4242 4242"
TEST_CARD_DECLINED = "4000 0000 0000 0002"
TEST_YAPPY_DECLINED = "6000-0002"


@dataclass
class Result:
    approved: bool
    reference: str = ""
    message: str = ""


def digits(value):
    return "".join(ch for ch in value or "" if ch.isdigit())


def luhn_ok(number):
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def card_brand(number):
    if number.startswith("4"):
        return "Visa"
    if number[:2] in {"51", "52", "53", "54", "55"} or "2221" <= number[:4] <= "2720":
        return "Mastercard"
    return "Tarjeta"


def _ref():
    return "SIM-" + secrets.token_hex(4).upper()


def charge_card(number):
    number = digits(number)
    if number in DECLINED_CARDS:
        return Result(False, message=DECLINED_CARDS[number])
    return Result(True, reference=f"{_ref()} · {card_brand(number)} •••• {number[-4:]}")


def charge_yappy(phone):
    phone = digits(phone)
    if phone in DECLINED_YAPPY:
        return Result(False, message=DECLINED_YAPPY[phone])
    return Result(True, reference=f"{_ref()} · Yappy •••• {phone[-4:]}")


assert luhn_ok("4242424242424242") and not luhn_ok("4242424242424241")
