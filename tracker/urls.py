from django.urls import path

from . import views

app_name = "tracker"

urlpatterns = [
    path("", views.CourseListView.as_view(), name="course_list"),
    path("courses/<int:course_pk>/", views.CourseDetailView.as_view(), name="course_detail"),
    path("courses/<int:course_pk>/sessions/new/", views.ClassSessionCreateView.as_view(), name="session_create"),
    path("courses/<int:course_pk>/sessions/<int:pk>/", views.SessionDetailView.as_view(), name="session_detail"),
]
