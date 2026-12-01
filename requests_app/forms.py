from django import forms

from .models import SupportRequest


class SupportRequestForm(forms.ModelForm):
    class Meta:
        model = SupportRequest
        fields = ["title", "category", "description"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "maxlength": 120}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
        }


class StatusChangeForm(forms.Form):
    status = forms.ChoiceField(
        choices=SupportRequest.Status.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    note = forms.CharField(
        required=False,
        max_length=255,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional note"}),
    )
