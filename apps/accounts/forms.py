from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from apps.core.forms import StyledFormMixin

from .models import Profile
from .validators import MIN_LENGTH, RULES, PasswordRequirementsValidator

User = get_user_model()


class LoginForm(StyledFormMixin, AuthenticationForm):
    username = forms.CharField(
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
    )
    password = forms.CharField(
        label="Contraseña", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    error_messages = {
        "invalid_login": "El correo o la contraseña no coinciden. Revisa ambos e inténtalo de nuevo.",
        "inactive": "Esta cuenta está desactivada.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].widget.attrs["class"] += " pr-12"  # espacio para el botón de mostrar


class RegisterForm(StyledFormMixin, UserCreationForm):
    first_name = forms.CharField(label="Nombre", max_length=60, widget=forms.TextInput(attrs={"autocomplete": "given-name"}))
    last_name = forms.CharField(label="Apellido", max_length=60, widget=forms.TextInput(attrs={"autocomplete": "family-name"}))
    email = forms.EmailField(label="Correo electrónico", widget=forms.EmailInput(attrs={"autocomplete": "email"}))

    error_messages = {**UserCreationForm.error_messages, "password_mismatch": "Las contraseñas no coinciden."}

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Contraseña"
        self.fields["password1"].help_text = ""  # la checklist de requisitos ocupa el lugar de la ayuda
        self.fields["password2"].label = "Confirmar contraseña"
        self.fields["password2"].help_text = ""
        for name in ("password1", "password2"):
            self.fields[name].widget.attrs["autocomplete"] = "new-password"
            self.fields[name].widget.attrs["class"] += " pr-12"  # espacio para el botón de mostrar
        # password2 ya no tiene ayuda: deja solo la referencia al error, si la hay
        attrs = self.fields["password2"].widget.attrs
        refs = [r for r in attrs.get("aria-describedby", "").split() if not r.endswith("_help")]
        if refs:
            attrs["aria-describedby"] = " ".join(refs)
        else:
            attrs.pop("aria-describedby", None)
        if "aria-describedby" not in self.fields["password1"].widget.attrs:
            self.fields["password1"].widget.attrs["aria-describedby"] = f"{self.field_id('password1')}_help"

    password_rules = RULES
    password_min_length = MIN_LENGTH

    def validate_password_for_user(self, user, password_field_name="password1"):
        # Igual que el de Django, con dos cambios: los errores van bajo «Contraseña» (no bajo la confirmación)
        # y «demasiado común» solo se muestra cuando ya se cumplen los requisitos de la checklist.
        password = self.cleaned_data.get(password_field_name)
        if not password:
            return
        try:
            password_validation.validate_password(password, user)
        except ValidationError as error:
            errors = error.error_list
            if any(e.code == PasswordRequirementsValidator.code for e in errors):
                errors = [e for e in errors if e.code != "password_too_common"]
            self.add_error(password_field_name, errors)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(username__iexact=email).exists():
            raise forms.ValidationError("Ya existe una cuenta con este correo. ¿Quieres iniciar sesión?")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data["email"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            Profile.objects.get_or_create(user=user)
        return user


class UserInfoForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        labels = {"first_name": "Nombre", "last_name": "Apellido", "email": "Correo electrónico"}

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(username__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Ese correo ya pertenece a otra cuenta.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = user.email
        if commit:
            user.save()
        return user


class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["phone", "province", "district", "address", "reference"]
        labels = {
            "phone": "Teléfono celular",
            "province": "Provincia",
            "district": "Distrito o corregimiento",
            "address": "Dirección",
            "reference": "Punto de referencia",
        }
        widgets = {"phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["province"].choices = [("", "Selecciona una provincia")] + list(self.fields["province"].choices)[1:]
