from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _

from .managers import CustomUserManager


# Liste des types de profils disponibles dans l'application.
class ProfileType(models.TextChoices):
    USER = 'USER', ("USER")
    AGENT = 'AGENT', ("AGENT")
    ADMIN = 'ADMIN', ("ADMIN")
    SUPERADMIN = 'SUPERADMIN', ("Super Admin")


class AppearancePreference(models.TextChoices):
    LIGHT = "light", _("Clair")
    DARK = "dark", _("Sombre")


ACCESS_SECTION_CHOICES = [
    ("home", _("Tableau de bord")),
    ("transactions", _("Transactions")),
    ("notifications", _("Notifications")),
    ("withdrawals", _("Demandes de retrait")),
    ("chat", _("Messagerie")),
    ("documents", _("Documents")),
    ("agent_space", _("Espace agent")),
    ("admin_space", _("Espace admin")),
    ("admin_users", _("Gestion des utilisateurs")),
    ("admin_agents", _("Gestion des agents")),
    ("admin_pockets", _("Gestion des pockets")),
    ("admin_transactions", _("Transactions administration")),
    ("admin_reports", _("Rapports")),
    ("admin_settings", _("Parametres du site")),
    ("admin_plans", _("Plans d'epargne")),
]

ACCESS_SECTION_VALUES = {value for value, _ in ACCESS_SECTION_CHOICES}


def get_default_access_sections(profile_type):
    default_sections = {
        ProfileType.USER: [
            "home",
            "transactions",
            "notifications",
            "withdrawals",
            "chat",
            "documents",
        ],
        ProfileType.AGENT: [
            "home",
            "transactions",
            "notifications",
            "withdrawals",
            "chat",
            "documents",
            "agent_space",
        ],
        ProfileType.ADMIN: [
            "home",
            "transactions",
            "notifications",
            "withdrawals",
            "chat",
            "documents",
            "admin_space",
            "admin_users",
            "admin_agents",
            "admin_pockets",
            "admin_transactions",
            "admin_reports",
            "admin_settings",
            "admin_plans",
        ],
        ProfileType.SUPERADMIN: [value for value, _ in ACCESS_SECTION_CHOICES],
    }
    return list(default_sections.get(profile_type, default_sections[ProfileType.USER]))


# Modele utilisateur personnalise base sur AbstractUser.
# Ici, l'email remplace le username comme identifiant principal.
class User(AbstractUser):

    # On supprime le champ username herite pour utiliser uniquement l'email.
    username = None
    email = models.EmailField(_("email address"), unique=True)
    telephone = models.CharField(max_length=50)
    nif_or_cin = models.CharField(max_length=100)
    # Photo d'identite de l'utilisateur.
    identity_photo = models.ImageField(upload_to='users/identity_photos/', null=True, blank=True)
    # Photo de la piece d'identification (CIN, passeport, etc.).
    id_document_photo = models.ImageField(upload_to='users/id_documents/', null=True, blank=True)

    # Champ utilise pour l'authentification.
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    # Manager personnalise pour gerer correctement la creation des utilisateurs.
    objects = CustomUserManager()

    def __str__(self):
        return f'{self.first_name} {self.last_name}, {self.telephone}'


# Stocke un code secret propre a chaque utilisateur.
# La relation OneToOne garantit qu'un utilisateur n'a qu'un seul code.
class UserCode(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='user_code'
    )
    secret_code = models.CharField(max_length=128)


# Contient les informations de profil associees a un utilisateur.
class Profile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile'
    )
    # Le type permet de distinguer un utilisateur simple, un agent ou un administrateur.
    type = models.CharField(
        max_length=100,
        choices=ProfileType.choices,
        default=ProfileType.USER
    )
    is_blocked = models.BooleanField(default=False)
    uses_custom_access = models.BooleanField(default=False)
    access_sections = models.JSONField(default=list, blank=True)
    preferred_language = models.CharField(max_length=5, blank=True, default="")
    preferred_appearance_mode = models.CharField(
        max_length=10,
        choices=AppearancePreference.choices,
        blank=True,
        default="",
    )
    preferred_primary_color = models.CharField(max_length=20, blank=True, default="")
    preferred_secondary_color = models.CharField(max_length=20, blank=True, default="")
    preferred_heading_text_color = models.CharField(max_length=20, blank=True, default="")
    preferred_body_text_color = models.CharField(max_length=20, blank=True, default="")
    preferred_muted_text_color = models.CharField(max_length=20, blank=True, default="")
    preferred_sidebar_text_color = models.CharField(max_length=20, blank=True, default="")

    def __str__(self):
        return f"{self.user.email} - {self.type}"

    @property
    def effective_access_sections(self):
        if self.uses_custom_access:
            normalized_sections = []
            for section in self.access_sections or []:
                if section in ACCESS_SECTION_VALUES and section not in normalized_sections:
                    normalized_sections.append(section)
            return normalized_sections
        return get_default_access_sections(self.type)

    def set_custom_access_sections(self, sections):
        valid_sections = []
        for section_value, _section_label in ACCESS_SECTION_CHOICES:
            if section_value in (sections or []) and section_value not in valid_sections:
                valid_sections.append(section_value)
        self.access_sections = valid_sections
        self.uses_custom_access = True

    def reset_access_sections(self):
        self.access_sections = []
        self.uses_custom_access = False

    def reset_personalization(self):
        self.preferred_language = ""
        self.preferred_appearance_mode = ""
        self.preferred_primary_color = ""
        self.preferred_secondary_color = ""
        self.preferred_heading_text_color = ""
        self.preferred_body_text_color = ""
        self.preferred_muted_text_color = ""
        self.preferred_sidebar_text_color = ""


class ChatMessage(models.Model):
    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="sent_chat_messages",
    )
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="received_chat_messages",
    )
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"{self.sender} -> {self.recipient}"
