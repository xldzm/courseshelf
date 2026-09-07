import json

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType


def audit(actor, target, action_name, flag=CHANGE, **values):
    LogEntry.objects.create(
        user_id=actor.pk, content_type=ContentType.objects.get_for_model(target), object_id=str(target.pk),
        object_repr=f'{target._meta.label}:{target.pk}', action_flag=flag,
        change_message=json.dumps({'action': action_name, **values}),
    )
