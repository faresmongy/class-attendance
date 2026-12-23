from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Course(models.Model):
    code = models.CharField(max_length=12, unique=True)
    name = models.CharField(max_length=120)
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="courses_taught",
    )
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.name}"

    def is_taught_by(self, user):
        return self.teacher_id == user.id


class Student(models.Model):
    full_name = models.CharField(max_length=120)
    email = models.EmailField(unique=True)
    enrolled_at = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class Enrollment(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="enrollments")
    joined_on = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ["student__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["course", "student"], name="unique_enrollment"),
        ]

    def __str__(self):
        return f"{self.student} in {self.course.code}"


class ClassSession(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="sessions")
    date = models.DateField()
    topic = models.CharField(max_length=160)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["course", "date"], name="unique_session_per_day"),
        ]

    def __str__(self):
        return f"{self.course.code} on {self.date:%d %b %Y}"


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    ATTENDED_STATUSES = [Status.PRESENT, Status.LATE]

    session = models.ForeignKey(ClassSession, on_delete=models.CASCADE, related_name="records")
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name="attendance_records")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PRESENT)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["enrollment__student__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["session", "enrollment"], name="unique_record_per_session"),
        ]

    def __str__(self):
        return f"{self.enrollment.student} - {self.get_status_display()}"

    def clean(self):
        super().clean()
        if self.status and self.status not in self.Status.values:
            raise ValidationError({"status": "Unknown attendance status."})
        if self.session_id and self.enrollment_id:
            if self.session.course_id != self.enrollment.course_id:
                raise ValidationError("That student is not enrolled in this course.")
