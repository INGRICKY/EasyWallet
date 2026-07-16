from django import forms

from accounts.models import ACCESS_SECTION_CHOICES, ProfileType

from .models import HomeBanner, SiteSettings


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
    appearance_mode = forms.ChoiceField(
        choices=[("dark", "TF sombre"), ("light", "TF clair")],
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Theme",
    )

    class Meta:
        model = SiteSettings
        fields = [
            "site_name",
            "support_email",
            "logo",
            "hero_image",
            "appearance_mode",
            "withdrawals_allowed_after_days",
            "help_document",
            "policy_document",
        ]
        labels = {
            "site_name": "Nom du site",
            "support_email": "Email support",
            "appearance_mode": "Theme",
            "withdrawals_allowed_after_days": "Delai minimum avant retrait (jours)",
            "help_document": "Guide d'aide",
            "policy_document": "Document de politique",
        }
        widgets = {
            "site_name": forms.TextInput(attrs={"class": "form-control"}),
            "support_email": forms.EmailInput(attrs={"class": "form-control"}),
            "appearance_mode": forms.Select(attrs={"class": "form-control"}),
            "withdrawals_allowed_after_days": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
        }

    def clean(self):
        cleaned_data = super().clean()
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
