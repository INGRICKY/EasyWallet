from django import forms
from django.contrib.auth.models import User
from .models import AgentInfo

class AgentInfoForm(forms.ModelForm):
    class Meta:
        model = AgentInfo
        fields = ['proof']
        widgets = {
            'proof': forms.FileInput(attrs={'class': 'form-control'}),
        }