from django import forms
from django.core.exceptions import ValidationError

from accounts.models import ACCESS_SECTION_CHOICES, ProfileType

from .models import HomeBanner, SiteSettings


def _normalize_hex_color(value, *, required=True):
    cleaned_value = (value or "").strip()
    if not cleaned_value:
        if required:
            raise ValidationError("Veuillez choisir une couleur valide.")
        return ""

    if not cleaned_value.startswith("#"):
        cleaned_value = f"#{cleaned_value}"

    if len(cleaned_value) not in {4, 7}:
        raise ValidationError("Utilisez une couleur hexadecimale valide.")

    try:
        int(cleaned_value[1:], 16)
    except ValueError as exc:
        raise ValidationError("Utilisez une couleur hexadecimale valide.") from exc

    return cleaned_value


class HomeBannerForm(forms.ModelForm):
    class Meta:
        model = HomeBanner
        fields = [
            "title",
            "subtitle",
            "description",
            "image",
            "primary_button_label",
            "primary_button_url",
            "secondary_button_label",
            "secondary_button_url",
            "order",
            "is_active",
        ]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "subtitle": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "primary_button_label": forms.TextInput(attrs={"class": "form-control"}),
            "primary_button_url": forms.TextInput(attrs={"class": "form-control"}),
            "secondary_button_label": forms.TextInput(attrs={"class": "form-control"}),
            "secondary_button_url": forms.TextInput(attrs={"class": "form-control"}),
            "order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = [
            "site_name",
            "support_email",
            "logo",
            "hero_image",
            "primary_color",
            "secondary_color",
            "heading_text_color",
            "body_text_color",
            "muted_text_color",
            "sidebar_background_color",
            "sidebar_text_color",
            "appearance_mode",
            "default_language",
            "withdrawals_allowed_after_days",
            "help_document",
            "policy_document",
        ]
        labels = {
            "site_name": "Nom du site",
            "support_email": "Email support",
            "primary_color": "Couleur principale",
            "secondary_color": "Couleur secondaire",
            "heading_text_color": "Couleur des titres",
            "body_text_color": "Couleur du texte",
            "muted_text_color": "Couleur du texte secondaire",
            "sidebar_background_color": "Fond de la barre laterale",
            "sidebar_text_color": "Texte de la barre laterale",
            "appearance_mode": "Mode d'apparence",
            "default_language": "Langue par defaut",
            "withdrawals_allowed_after_days": "Delai minimum avant retrait (jours)",
            "help_document": "Guide d'aide",
            "policy_document": "Document de politique",
        }
        widgets = {
            "site_name": forms.TextInput(attrs={"class": "form-control"}),
            "support_email": forms.EmailInput(attrs={"class": "form-control"}),
            "primary_color": forms.TextInput(attrs={"class": "form-control", "type": "color"}),
            "secondary_color": forms.TextInput(attrs={"class": "form-control", "type": "color"}),
            "heading_text_color": forms.TextInput(attrs={"class": "form-control", "type": "color"}),
            "body_text_color": forms.TextInput(attrs={"class": "form-control", "type": "color"}),
            "muted_text_color": forms.TextInput(attrs={"class": "form-control", "type": "color"}),
            "sidebar_background_color": forms.TextInput(attrs={"class": "form-control", "type": "color"}),
            "sidebar_text_color": forms.TextInput(attrs={"class": "form-control", "type": "color"}),
            "appearance_mode": forms.Select(attrs={"class": "form-control"}),
            "default_language": forms.Select(
                attrs={"class": "form-control"},
                choices=[("ht", "Kreyol Ayisyen"), ("fr", "Francais"), ("en", "English")],
            ),
            "withdrawals_allowed_after_days": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
        }

    def clean(self):
        cleaned_data = super().clean()
        for field_name in [
            "primary_color",
            "secondary_color",
            "heading_text_color",
            "body_text_color",
            "muted_text_color",
            "sidebar_background_color",
            "sidebar_text_color",
        ]:
            cleaned_data[field_name] = _normalize_hex_color(cleaned_data.get(field_name), required=True)
        return cleaned_data


class RoleAssignmentForm(forms.Form):
    user_id = forms.IntegerField(widget=forms.HiddenInput())
    profile_type = forms.ChoiceField(
        choices=ProfileType.choices,
        widget=forms.Select(attrs={"class": "form-control"}),
    )


class AccessControlForm(forms.Form):
    user_id = forms.IntegerField(widget=forms.HiddenInput())
    is_blocked = forms.BooleanField(required=False)
    access_sections = forms.MultipleChoiceField(
        choices=ACCESS_SECTION_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple(),
    )
