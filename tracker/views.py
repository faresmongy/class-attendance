from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView

from .forms import AttendanceFormSet, ClassSessionForm
from .mixins import CourseAccessMixin
from .models import AttendanceRecord, ClassSession, Course


def mark_everyone_present(session):
    """A new session starts with the whole class present.

    The teacher then changes the exceptions. One insert for the roster, so it
    either lands with the session or not at all.
    """
    AttendanceRecord.objects.bulk_create(
        AttendanceRecord(session=session, enrollment=enrollment)
        for enrollment in session.course.enrollments.all()
    )


def student_rows(course):
    """One row per enrolled student with their attendance numbers."""
    enrollments = course.enrollments.select_related("student").annotate(
        total=Count("attendance_records"),
        excused=Count("attendance_records", filter=Q(attendance_records__status=AttendanceRecord.Status.EXCUSED)),
        attended=Count(
            "attendance_records",
            filter=Q(attendance_records__status__in=AttendanceRecord.ATTENDED_STATUSES),
        ),
    )
    rows = []
    for enrollment in enrollments:
        counted = enrollment.total - enrollment.excused
        rows.append(
            {
                "student": enrollment.student,
                "attended": enrollment.attended,
                "counted": counted,
                "rate": round(enrollment.attended * 100 / counted) if counted else None,
            }
        )
    return rows


class CourseListView(LoginRequiredMixin, ListView):
    template_name = "tracker/course_list.html"
    context_object_name = "courses"

    def get_queryset(self):
        return (
            Course.objects.filter(teacher=self.request.user)
            .annotate(
                student_count=Count("enrollments", distinct=True),
                session_count=Count("sessions", distinct=True),
            )
            .order_by("code")
        )


class CourseDetailView(CourseAccessMixin, DetailView):
    template_name = "tracker/course_detail.html"
    context_object_name = "course"

    def get_object(self):
        return self.get_course()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rows"] = student_rows(self.object)
        context["sessions"] = self.object.sessions.all()
        return context


class ClassSessionCreateView(CourseAccessMixin, CreateView):
    model = ClassSession
    form_class = ClassSessionForm
    template_name = "tracker/session_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["course"] = self.get_course()
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["course"] = self.get_course()
        return context

    def form_valid(self, form):
        form.instance.course = self.get_course()
        # The session and its roster are one write: a failure on either leaves
        # neither behind, so a session can never appear half-populated.
        with transaction.atomic():
            self.object = form.save()
            mark_everyone_present(self.object)
        messages.success(self.request, "Session added. Mark anyone who was not there.")
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        return reverse("tracker:session_detail", args=[self.get_course().pk, self.object.pk])


class SessionDetailView(CourseAccessMixin, View):
    template_name = "tracker/session_detail.html"

    def get_session(self):
        return get_object_or_404(ClassSession, pk=self.kwargs["pk"], course=self.get_course())

    def build_formset(self, session, data=None):
        records = session.records.select_related("enrollment__student").order_by("enrollment__student__full_name")
        return AttendanceFormSet(data, queryset=records, prefix="records", session=session)

    def render_page(self, request, session, formset):
        return render(
            request,
            self.template_name,
            {"course": self.get_course(), "session": session, "formset": formset},
        )

    def get(self, request, *args, **kwargs):
        session = self.get_session()
        return self.render_page(request, session, self.build_formset(session))

    def post(self, request, *args, **kwargs):
        session = self.get_session()
        formset = self.build_formset(session, data=request.POST)
        if formset.is_valid():
            # All rows or none: a failure on a later row rolls back the earlier
            # ones, so the teacher never gets a half-saved register.
            with transaction.atomic():
                formset.save()
            messages.success(request, "Attendance saved.")
            return redirect("tracker:session_detail", course_pk=self.get_course().pk, pk=session.pk)
        return self.render_page(request, session, formset)
