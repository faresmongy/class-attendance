from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from .models import Course


class CourseAccessMixin(LoginRequiredMixin):
    """Loads the course from the URL and lets only its teacher through."""

    def get_course(self):
        if not hasattr(self, "_course"):
            self._course = get_object_or_404(Course, pk=self.kwargs["course_pk"])
        return self._course

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not self.get_course().is_taught_by(request.user):
            raise PermissionDenied("You do not teach this course.")
        return super().dispatch(request, *args, **kwargs)
