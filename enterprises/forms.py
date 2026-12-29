from django import forms

from .models import Enterprise, EnterpriseSettings


class EnterpriseIdentityForm(forms.ModelForm):
    class Meta:
        model = Enterprise
        fields = [
            "legal_name",
            "display_name",
            "slug",
            "telephone",
            "support_email",
            "address",
            "currency",
        ]
        widgets = {
            field: forms.TextInput(attrs={"class": "form-control"})
            for field in fields
        }


class EnterpriseBrandingForm(forms.ModelForm):
    class Meta:
        model = EnterpriseSettings
        fields = [
            "site_name",
            "logo",
            "favicon",
            "hero_image",
            "appearance_mode",
        ]
        widgets = {
            "site_name": forms.TextInput(attrs={"class": "form-control"}),
            "appearance_mode": forms.Select(attrs={"class": "form-control"}),
        }


class EnterpriseOperationsForm(forms.ModelForm):
    class Meta:
        model = EnterpriseSettings
        fields = [
            "support_email",
            "support_telephone",
            "withdrawals_allowed_after_days",
            "help_document",
            "policy_client_document",
            "policy_agent_document",
            "policy_admin_document",
        ]
        widgets = {
            "support_email": forms.EmailInput(attrs={"class": "form-control"}),
            "support_telephone": forms.TextInput(attrs={"class": "form-control"}),
            "withdrawals_allowed_after_days": forms.NumberInput(
                attrs={"class": "form-control", "min": 0}
            ),
        }

