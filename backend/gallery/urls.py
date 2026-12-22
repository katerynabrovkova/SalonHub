from django.urls import path

from gallery import views

app_name = "gallery"

urlpatterns = [
    path("gallery/", views.GalleryListView.as_view(), name="gallery-list"),
]
