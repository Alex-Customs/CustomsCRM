"""Построение Postgres FTS-вектора для фрагментов НПА."""
from django.contrib.postgres.search import SearchVector

from .models import DocumentFragment


def search_vector_expression():
    return (
        SearchVector('number', weight='A', config='russian') +
        SearchVector('title', weight='A', config='russian') +
        SearchVector('path', weight='A', config='russian') +
        SearchVector('text_plain', weight='B', config='russian')
    )


def rebuild_search_vectors(queryset=None):
    qs = queryset if queryset is not None else DocumentFragment.objects.all()
    count = qs.count()
    qs.update(search_vector=search_vector_expression())
    return count
