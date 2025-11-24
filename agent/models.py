from django.db import models
from django.contrib.auth import get_user_model
from itertools import chain
import datetime
# Create your models here.
User = get_user_model()

class Status(models.TextChoices):
    WAITING_VALIDATION = 'WAITING_VALIDATION', ("Waiting validation")
    CANCEL = 'CANCEL', ("Cancel")
    COMPLETE = 'COMPLETE', ("Complete")

class AgentInfo(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        related_name='agent_info'
    )
    proof = models.FileField(upload_to='assets/', help_text="Fichier média (image)",max_length=10000)
    status = models.CharField(('Status'),max_length=25,choices=Status.choices,default=Status.WAITING_VALIDATION,blank=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def to_dict(self):
        opts = self._meta
        data = {}
        for f in chain(opts.concrete_fields, opts.private_fields):
            if not isinstance(f.value_from_object(self), (models.ImageField.attr_class, models.FileField.attr_class)):
                data[f.name] =  f.value_from_object(self).isoformat() if isinstance(f.value_from_object(self), (datetime.date, datetime.datetime))  else f.value_from_object(self)
           
        for f in opts.many_to_many:
            data[f.name] = [i.id for i in f.value_from_object(self)]
        return data