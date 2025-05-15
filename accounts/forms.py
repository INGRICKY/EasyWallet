from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import *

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
    
    def save(self, request):
        user = super(CustomSignupForm, self).save(request)
        return user
    
class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name','last_name']  # Ajoutez d'autres champs si nécessaire


class UserCodeForm(forms.ModelForm):
    class Meta:
        model = UserCode
        fields = ['secret_code']
        widgets = {
            'secret_code': forms.TextInput(attrs={'type': 'password'}),
        }
