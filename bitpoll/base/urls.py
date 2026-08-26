from django.urls import path

from . import views

urlpatterns = [
    path('settings/', views.user_settings, name='settings'),
    path('settings/export/', views.user_export, name='settings_export'),
    path('', views.index, name='index'),
    path('imprint/', views.imprint, name='imprint'),
    path('about/', views.about, name='about'),
    path('licenses/', views.licenses, name='base_licenses'),
    path('technical_info/', views.tecnical, name='technical'),
    path('autocomplete', views.autocomplete, name='base_autocomplete'),
    path('problems', views.problems, name='base_problems'),
    path('privacy/', views.privacy, name='privacy'),
    path('robots.txt', views.robots, name='robots'),
]
