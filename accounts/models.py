from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _

from .managers import CustomUserManager
class ProfileType(models.TextChoices):
    USER ='USER',("USER")
    AGENT = 'AGENT', ("AGENT")
    ADMIN = 'ADMIN', ("ADMIN")
    SUPERADMIN = 'SUPERADMIN', ("Super Admin")

class User(AbstractUser):

    username = None
    email = models.EmailField(_("email address"), unique=True)
    telephone = models.CharField(max_length=50,)
    nif_or_cin = models.CharField(max_length=100,)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    def __str__(self):
        return f'{self.first_name} {self.last_name}, {self.telephone},{self.email}'
    
class UserCode(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        related_name='user_code'
    )
    secret_code = models.CharField(max_length=128)

class Profile(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        related_name='profile'
    )
    type = models.CharField(
        max_length=100, 
        choices=ProfileType.choices,
        default=ProfileType.USER
    )
      