from django import forms
from django.core.exceptions import ValidationError
from django.forms import BaseModelFormSet, modelformset_factory
from django.utils import timezone

from .models import AttendanceRecord, ClassSession


class ClassSessionForm(forms.ModelForm):
    class Meta:
        model = ClassSession
        fields = ["date", "topic"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, course=None, **kwargs):
        self.course = course
        super().__init__(*args, **kwargs)

    def clean_topic(self):
        topic = (self.cleaned_data["topic"] or "").strip()
        if not topic:
            raise ValidationError("Give this session a topic.")
        return topic

    def clean_date(self):
        date = self.cleaned_data["date"]
        if date > timezone.localdate():
            raise ValidationError("This class has not happened yet.")
        if self.course and self.course.sessions.filter(date=date).exclude(pk=self.instance.pk).exists():
            raise ValidationError("A session already exists for this date.")
        return date


class BaseAttendanceFormSet(BaseModelFormSet):
    """Attendance rows that can only belong to the session being edited.

    The queryset already narrows the rows the page renders. This repeats the
    check on whatever comes back in the POST, so an id edited by hand cannot
    reach another session, and a row for a student who is not on this roster is
    rejected instead of being dropped silently or saved as a new record.
    """

    def __init__(self, *args, session=None, **kwargs):
        self.session = session
        super().__init__(*args, **kwargs)

    def clean(self):
        super().clean()

        allowed = set(self.get_queryset().values_list("pk", flat=True))
        submitted = []
        for form in self.forms:
            if not form.has_changed() and not form.instance.pk:
                continue  # a blank row; nothing to save
            record = form.instance
            if record.pk is None or record.pk not in allowed:
                raise ValidationError(
                    "That attendance record is not part of this session.",
                    code="record_not_in_session",
                )
            submitted.append(record.pk)

        if len(submitted) != len(set(submitted)):
            raise ValidationError(
                "The same student was submitted twice for this session.",
                code="duplicate_record",
            )


AttendanceFormSet = modelformset_factory(
    AttendanceRecord,
    formset=BaseAttendanceFormSet,
    fields=["status"],
    extra=0,
    can_delete=False,
)
