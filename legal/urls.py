from django.urls import path

from . import views

app_name = 'legal'

urlpatterns = [
    path('', views.legal_index, name='legal_index'),
    path('doc/<int:doc_id>/', views.legal_document_detail, name='legal_document_detail'),
    path('doc/<int:doc_id>/diff/', views.legal_document_diff, name='legal_document_diff'),

    path('api/search/', views.api_legal_search, name='api_legal_search'),
    path('api/measures/', views.api_legal_measures, name='api_legal_measures'),
    path('api/doc/<int:doc_id>/', views.api_legal_document, name='api_legal_document'),
    path('api/diff/<int:doc_id>/', views.api_legal_diff, name='api_legal_diff'),
    path('api/notes/', views.api_legal_notes, name='api_legal_notes'),
]
