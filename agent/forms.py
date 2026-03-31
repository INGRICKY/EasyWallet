from django import forms

from .models import AgentInfo


class AgentInfoForm(forms.ModelForm):
    class Meta:
        model = AgentInfo
        fields = []

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        if self.user and not self.user.id_document_photo:
            raise forms.ValidationError(
                "Veuillez d'abord ajouter la photo de votre piece d'identification dans votre profil."
            )
        return cleaned_data
