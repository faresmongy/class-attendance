from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import ClassSession


class ClassSessionForm(forms.ModelForm):
    class Meta:
        model = ClassSession
        fields = ["date", "topic"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, course=None, **kwargs):
        self.course = course
        super().__init__(*args, **kwargs)

    def clean_date(self):
        date = self.cleaned_data["date"]
        if date > timezone.localdate():
            raise ValidationError("This class has not happened yet.")
        if self.course and self.course.sessions.filter(date=date).exclude(pk=self.instance.pk).exists():
            raise ValidationError("A session already exists for this date.")
        return date
