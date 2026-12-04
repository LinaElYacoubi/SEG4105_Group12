"""Forms for assignment and consultation outcomes."""
from django import forms

from requests_app.models import SupportRequest

from . import services
from .models import ConsultationOutcome


class AssignForm(forms.Form):
    """Coordinator picks a support staff member for a request."""

    staff = forms.ModelChoiceField(
        queryset=None,
        empty_label='Choose staff…',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    note = forms.CharField(
        required=False,
        max_length=200,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional note'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['staff'].queryset = services.staff_members()


class OutcomeForm(forms.ModelForm):
    """Staff record what happened in a consultation."""

    class Meta:
        model = ConsultationOutcome
        fields = ['result', 'related_request', 'notes', 'follow_up_date']
        widgets = {
            'result': forms.Select(attrs={'class': 'form-select'}),
            'related_request': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'follow_up_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }
        labels = {'related_request': 'Related request (optional)'}

    def __init__(self, *args, appointment, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['related_request'].queryset = SupportRequest.objects.filter(
            requester=appointment.requester
        )
        self.fields['related_request'].empty_label = 'None'

    def clean(self):
        cleaned = super().clean()
        if (cleaned.get('result') == ConsultationOutcome.Result.FOLLOW_UP
                and not cleaned.get('follow_up_date')):
            self.add_error('follow_up_date', 'Choose a follow-up date.')
        return cleaned
