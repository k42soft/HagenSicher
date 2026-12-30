from django.urls import path

from hagensicher import views

urlpatterns = [
    path("", views.startseite, name="startseite"),
    path("zustand/", views.zustand, name="zustand"),
]
