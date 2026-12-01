"""Requisitos de contraseña. La checklist del registro (static/js/app.js) aplica las mismas reglas en vivo."""

from django.core.exceptions import ValidationError

MIN_LENGTH = 8

# (clave, texto de la checklist, fragmento para el mensaje de error)
RULES = [
    ("length", f"Al menos {MIN_LENGTH} caracteres", f"{MIN_LENGTH} caracteres"),
    ("letter", "Al menos una letra", "una letra"),
    ("number", "Al menos un número", "un número"),
    ("special", "Al menos un carácter especial", "un carácter especial"),
]


def unmet_rules(password):
    """Claves de las reglas que la contraseña no cumple, en el orden de RULES."""
    checks = {
        "length": len(password) >= MIN_LENGTH,
        "letter": any(ch.isalpha() for ch in password),
        "number": any(ch in "0123456789" for ch in password),
        "special": any(not ch.isalnum() and not ch.isspace() for ch in password),
    }
    return [key for key, _, _ in RULES if not checks[key]]


def _join(parts):
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} y {parts[-1]}"


class PasswordRequirementsValidator:
    code = "password_requirements"

    def validate(self, password, user=None):
        missing = unmet_rules(password)
        if missing:
            fragments = [fragment for key, _, fragment in RULES if key in missing]
            raise ValidationError(f"Tu contraseña debe tener al menos {_join(fragments)}.", code=self.code)

    def get_help_text(self):
        return _join([text.lower() for _, text, _ in RULES]).capitalize() + "."


assert unmet_rules("Perfume2026!") == [] and unmet_rules("abc") == ["length", "number", "special"]
assert unmet_rules("ñandú_2026") == [] and unmet_rules("12345678") == ["letter", "special"]
