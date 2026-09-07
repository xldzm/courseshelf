import logging
import re
import unicodedata

import jieba
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector, SearchVectorField
from django.db import connection
from django.db.models import F, Value
from django.db.models.expressions import CombinedExpression
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import SearchIndex


jieba.setLogLevel(logging.WARNING)
HAN = re.compile(r'[\u3400-\u9fff]+')
ENGLISH = re.compile(r'[a-zA-Z0-9]+')


def language_parts(text):
    normalized = unicodedata.normalize('NFKC', text)
    chinese = ' '.join(token for run in HAN.findall(normalized) for token in jieba.cut(run, HMM=False) if token.strip())
    english = ' '.join(ENGLISH.findall(normalized))
    return english, chinese


def vector(text, config, weight):
    return SearchVector(Value(text), config=config, weight=weight)


def combined_vector(title, metadata, language, body_field):
    return CombinedExpression(
        vector(title, language, 'A') + vector(metadata, language, 'B'),
        '||', Coalesce(F(body_field), vector('', language, 'C')),
        output_field=SearchVectorField(),
    )


def refresh_index(resource, body=None, body_parts=None):
    if body is not None:
        english, chinese = body_parts if body_parts is not None else language_parts(body)
        SearchIndex.objects.filter(resource=resource).update(
            extracted_text=body,
            body_en_vector=vector(english, 'english', 'C'),
            body_zh_vector=vector(chinese, 'simple', 'C'),
        )
    title_en, title_zh = language_parts(resource.title)
    meta_en, meta_zh = language_parts(resource.description + ' ' + ' '.join(resource.tags.values_list('name', flat=True)))
    SearchIndex.objects.filter(resource=resource).update(
        search_en_vector=combined_vector(title_en, meta_en, 'english', 'body_en_vector'),
        search_zh_vector=combined_vector(title_zh, meta_zh, 'simple', 'body_zh_vector'),
        indexed_at=timezone.now(),
    )


def apply_search(queryset, text):
    if len(text) > 200:
        raise ValidationError({'q': 'Use at most 200 characters.'})
    if not text.strip():
        return queryset, False
    english, chinese = language_parts(text)
    with connection.cursor() as cursor:
        cursor.execute("SELECT numnode(plainto_tsquery('english', %s)), numnode(plainto_tsquery('simple', %s))", [english, chinese])
        en_count, zh_count = cursor.fetchone()
    rank = None
    for content, config, field, count in [
        (english, 'english', 'search_en_vector', en_count),
        (chinese, 'simple', 'search_zh_vector', zh_count),
    ]:
        if not count:
            continue
        query = SearchQuery(content, config=config, search_type='plain')
        queryset = queryset.filter(**{f'search_index__{field}': query})
        component = SearchRank(F(f'search_index__{field}'), query, normalization=32)
        rank = component if rank is None else rank + component
    if rank is None:
        raise ValidationError({'q': 'Enter searchable words, not only punctuation or stop words.'})
    return queryset.annotate(relevance=rank), True
