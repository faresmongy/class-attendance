from django.contrib import admin

from .models import AttendanceRecord, ClassSession, Course, Enrollment, Student


class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0
    autocomplete_fields = ["student"]


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "teacher", "student_total"]
    search_fields = ["code", "name"]
    list_filter = ["teacher"]
    inlines = [EnrollmentInline]

    @admin.display(description="Students")
    def student_total(self, course):
        return course.enrollments.count()


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["full_name", "email", "enrolled_at"]
    search_fields = ["full_name", "email"]


@admin.register(ClassSession)
class ClassSessionAdmin(admin.ModelAdmin):
    list_display = ["course", "date", "topic"]
    list_filter = ["course"]
    date_hierarchy = "date"


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ["session", "enrollment", "status", "updated_at"]
    list_filter = ["status"]
    list_select_related = ["session__course", "enrollment__student"]
