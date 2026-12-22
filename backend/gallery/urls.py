from django.urls import path

from gallery import views

app_name = "gallery"

urlpatterns = [
    path("gallery/", views.GalleryListView.as_view(), name="gallery-list"),
    path("gallery/home/", views.GalleryHomeView.as_view(), name="gallery-home"),
    path("gallery/filters/", views.GalleryFiltersView.as_view(), name="gallery-filters"),
]
