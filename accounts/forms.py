from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import *
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from savings.models import SavingAccount
from django.core.validators import RegexValidator
# Importing django.forms under a special namespace because of my old mistake
from django import forms 
from allauth.account.forms import SignupForm

class CustomUserCreationForm(UserCreationForm):
    

    class Meta:
        model = User
        exclude = ['date_joined','password']
            


class CustomUserChangeForm(forms.ModelForm):

    class Meta:
        model = User
        fields =['email','first_name','last_name']
        exclude = []



class CustomSignupForm(SignupForm):
    first_name = forms.CharField(required=True)
    last_name = forms.CharField(required=True)
    telephone = forms.CharField(required=True)
    nif_or_cin = forms.CharField(required=True)
    secret_code = forms.CharField(required=True)
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Remove username field
        self.fields.pop('username', None)
    
    def custom_signup(self, request, user):
        # This method is called by allauth after base user creation
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.telephone = self.cleaned_data['telephone']
        user.nif_or_cin = self.cleaned_data['nif_or_cin']
        user.save()
        
        # Create related objects
        UserCode.objects.create(
            user=user,
            secret_code=self.cleaned_data['secret_code']
        )
        Profile.objects.create(user=user, type=ProfileType.USER)
        SavingAccount.objects.create(user=user)
    
class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'telephone', 'nif_or_cin']
        labels = {
            'first_name': 'Prénom',
            'last_name': 'Nom',
            'telephone': 'Téléphone',
            'nif_or_cin': 'NIF/CIN',
        }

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