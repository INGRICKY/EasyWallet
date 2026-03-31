from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import AppearancePreference, Profile, User, UserCode
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from savings.models import SavingAccount
from django.core.validators import RegexValidator
# Importing django.forms under a special namespace because of my old mistake
from django import forms
from allauth.account.forms import SignupForm
from agent.models import AgentInfo


def _normalize_optional_hex_color(value):
    cleaned_value = (value or "").strip()
    if not cleaned_value:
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


class CustomUserCreationForm(UserCreationForm):

    class Meta:
        model = User
        exclude = ['date_joined', 'password']


class CustomUserChangeForm(forms.ModelForm):

    class Meta:
        model = User
        fields = ['email', 'first_name', 'last_name', 'identity_photo', 'id_document_photo']
        exclude = []


class CustomSignupForm(SignupForm):
    first_name = forms.CharField(required=True)
    last_name = forms.CharField(required=True)
    telephone = forms.CharField(required=True)
    nif_or_cin = forms.CharField(required=True)
    identity_photo = forms.ImageField(required=False)
    id_document_photo = forms.ImageField(required=False)
    secret_code = forms.CharField(required=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Remove username field
        self.fields.pop('username', None)

    def custom_signup(self, request, user):
        # This method is called by allauth after base user creation.
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.telephone = self.cleaned_data['telephone']
        user.nif_or_cin = self.cleaned_data['nif_or_cin']
        user.identity_photo = self.cleaned_data.get('identity_photo')
        user.id_document_photo = self.cleaned_data.get('id_document_photo')
        user.save()

        # Create related objects
        UserCode.objects.update_or_create(
            user=user,
            defaults={'secret_code': self.cleaned_data['secret_code']}
        )
        SavingAccount.objects.get_or_create(user=user)

        # If an ID document is provided at signup, create AgentInfo automatically.
        if user.id_document_photo:
            AgentInfo.objects.get_or_create(user=user)


class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'telephone', 'nif_or_cin', 'identity_photo', 'id_document_photo']
        labels = {
            'first_name': 'Prenom',
            'last_name': 'Nom',
            'telephone': 'Telephone',
            'nif_or_cin': 'NIF/CIN',
            'identity_photo': "Photo d'identite",
            'id_document_photo': "Photo de piece d'identification",
        }
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'telephone': forms.TextInput(attrs={'class': 'form-control'}),
            'nif_or_cin': forms.TextInput(attrs={'class': 'form-control'}),
            'identity_photo': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'id_document_photo': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }


class UserPreferenceForm(forms.ModelForm):
    preferred_language = forms.ChoiceField(
        choices=[
            ("", "Parametre du site"),
            ("ht", "Kreyol Ayisyen"),
            ("fr", "Francais"),
            ("en", "English"),
        ],
        required=False,
        widget=forms.Select(attrs={'class': 'form-control'}),
        label="Langue preferee",
    )
    preferred_appearance_mode = forms.ChoiceField(
        choices=[("", "Parametre du site"), *AppearancePreference.choices],
        required=False,
        widget=forms.Select(attrs={'class': 'form-control'}),
        label="Theme prefere",
    )
    preferred_primary_color = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '#1fb5ac'}),
        label="Couleur principale personnelle",
    )
    preferred_secondary_color = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '#17384f'}),
        label="Couleur secondaire personnelle",
    )
    preferred_heading_text_color = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '#17384f'}),
        label="Couleur des titres",
    )
    preferred_body_text_color = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '#2f3c4d'}),
        label="Couleur du texte",
    )
    preferred_muted_text_color = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '#5f6b7a'}),
        label="Couleur du texte secondaire",
    )
    preferred_sidebar_text_color = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '#e5eefb'}),
        label="Couleur du texte du menu",
    )

    class Meta:
        model = Profile
        fields = [
            'preferred_language',
            'preferred_appearance_mode',
            'preferred_primary_color',
            'preferred_secondary_color',
            'preferred_heading_text_color',
            'preferred_body_text_color',
            'preferred_muted_text_color',
            'preferred_sidebar_text_color',
        ]

    def clean(self):
        cleaned_data = super().clean()
        for field_name in [
            'preferred_primary_color',
            'preferred_secondary_color',
            'preferred_heading_text_color',
            'preferred_body_text_color',
            'preferred_muted_text_color',
            'preferred_sidebar_text_color',
        ]:
            cleaned_data[field_name] = _normalize_optional_hex_color(cleaned_data.get(field_name))
        return cleaned_data


class UserCodeForm(forms.ModelForm):
    class Meta:
        model = UserCode
        fields = ['secret_code']
        widgets = {
            'secret_code': forms.TextInput(attrs={'type': 'password'}),
        }


class PasswordChangeForm(forms.Form):
    old_password = forms.CharField(
        label="Ancien mot de passe ..,",
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        required=True
    )
    new_password1 = forms.CharField(
        label="Nouveau mot de passe",
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        required=True,
        validators=[validate_password]
    )
    new_password2 = forms.CharField(
        label="Confirmation du nouveau mot de passe",
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        required=True
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_old_password(self):
        old_password = self.cleaned_data.get('old_password')
        if not self.user.check_password(old_password):
            raise ValidationError("L'ancien mot de passe est incorrect")
        return old_password

    def clean(self):
        cleaned_data = super().clean()
        new_password1 = cleaned_data.get('new_password1')
        new_password2 = cleaned_data.get('new_password2')

        if new_password1 and new_password2 and new_password1 != new_password2:
            raise ValidationError("Les nouveaux mots de passe ne correspondent pas")

        return cleaned_data
