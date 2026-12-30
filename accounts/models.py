from django.db import models
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.hashers import check_password, identify_hasher, make_password

from .managers import CustomUserManager


# Liste des types de profils disponibles dans l'application.
class ProfileType(models.TextChoices):
    USER = 'USER', ("USER")
    AGENT = 'AGENT', ("Employe")
    ADMIN = 'ADMIN', ("ADMIN")
    SUPERADMIN = 'SUPERADMIN', ("Super Admin")


class EmployeeStatus(models.TextChoices):
    CASHIER = "CASHIER", "Caissier(ere)"
    ACCOUNTANT = "ACCOUNTANT", "Comptable"
    SECRETARY = "SECRETARY", "Secretaire"
    HUMAN_RESOURCES = "HUMAN_RESOURCES", "Ressource humaine"


class AppearancePreference(models.TextChoices):
    LIGHT = "light", "Clair"
    DARK = "dark", "Sombre"


ACCESS_SECTION_CHOICES = [
    ("home", "Tableau de bord"),
    ("subscriptions", "Abonnements"),
    ("transactions", "Transactions"),
    ("notifications", "Notifications"),
    ("withdrawals", "Demandes de retrait"),
    ("chat", "Messagerie"),
    ("documents", "Documents"),
    ("agent_space", "Espace caissier"),
    ("admin_space", "Espace admin"),
    ("admin_users", "Gestion des utilisateurs"),
    ("admin_clients", "Gestion des clients"),
    ("admin_agents", "Gestion des employes"),
    ("employee_payroll", "Payroll employe"),
    ("admin_pockets", "Gestion des pockets"),
    ("admin_transactions", "Transactions administration"),
    ("admin_reports", "Rapports"),
    ("admin_settings", "Parametres du site"),
    ("admin_plans", "Plans d'epargne"),
    ("devices", "Appareils"),
]

ACCESS_SECTION_VALUES = {value for value, _ in ACCESS_SECTION_CHOICES}


def get_default_access_sections(profile_type):
    default_sections = {
        ProfileType.USER: [
            "home",
            "subscriptions",
            "transactions",
            "notifications",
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
            "devices",
        ],
        ProfileType.ADMIN: [
            "home",
            "subscriptions",
            "transactions",
            "notifications",
            "withdrawals",
            "chat",
            "documents",
            "admin_space",
            "admin_users",
            "admin_clients",
            "admin_agents",
            "admin_pockets",
            "admin_transactions",
            "admin_reports",
            "employee_payroll",
            "admin_settings",
            "admin_plans",
            "devices",
        ],
        ProfileType.SUPERADMIN: [value for value, _ in ACCESS_SECTION_CHOICES],
    }
    return list(default_sections.get(profile_type, default_sections[ProfileType.USER]))


def get_default_employee_access_sections(employee_status):
    default_sections = {
        EmployeeStatus.CASHIER: [
            "home",
            "admin_users",
            "admin_clients",
            "transactions",
            "admin_transactions",
            "agent_space",
            "notifications",
            "chat",
            "documents",
            "devices",
        ],
        EmployeeStatus.ACCOUNTANT: [
            "home",
            "admin_users",
            "admin_clients",
            "transactions",
            "admin_transactions",
            "admin_reports",
            "admin_agents",
            "employee_payroll",
            "notifications",
            "chat",
            "documents",
            "devices",
        ],
        EmployeeStatus.SECRETARY: [
            "home",
            "admin_agents",
            "admin_users",
            "admin_clients",
            "transactions",
            "admin_transactions",
            "admin_reports",
            "notifications",
            "chat",
            "documents",
            "devices",
        ],
        EmployeeStatus.HUMAN_RESOURCES: [
            "home",
            "admin_agents",
            "admin_users",
            "admin_clients",
            "transactions",
            "admin_transactions",
            "admin_reports",
            "notifications",
            "chat",
            "documents",
            "devices",
        ],
    }
    return list(default_sections.get(employee_status, default_sections[EmployeeStatus.CASHIER]))


# Modele utilisateur personnalise base sur AbstractUser.
# Ici, l'email remplace le username comme identifiant principal.
class User(AbstractUser):

    # On supprime le champ username herite pour utiliser uniquement l'email.
    username = None
    email = models.EmailField("adresse email", unique=True)
    telephone = models.CharField(max_length=50)
    nif_or_cin = models.CharField(max_length=100)
    # Photo d'identite de l'utilisateur.
    identity_photo = models.ImageField(upload_to='users/identity_photos/', null=True, blank=True)
    # Photo de la piece d'identification (CIN, passeport, etc.).
    id_document_photo = models.ImageField(upload_to='users/id_documents/', null=True, blank=True)
    # Verso de la piece d'identification (scan recadre sans arriere-plan).
    id_document_back_photo = models.ImageField(upload_to='users/id_documents/', null=True, blank=True)

    # Verification KYC du document. Un statut automatique n'est pas une preuve
    # d'authenticite gouvernementale; les cas suspects restent en revue manuelle.
    id_document_type = models.CharField(max_length=30, blank=True, default='')
    id_document_number = models.CharField(max_length=100, blank=True, default='')
    id_document_issue_date = models.DateField(null=True, blank=True)
    id_document_expiry_date = models.DateField(null=True, blank=True)
    kyc_document_status = models.CharField(max_length=30, blank=True, default='PENDING')
    kyc_document_score = models.PositiveSmallIntegerField(default=0)
    kyc_document_notes = models.TextField(blank=True, default='')
    kyc_document_checked_at = models.DateTimeField(null=True, blank=True)
    kyc_ocr_confidence = models.PositiveSmallIntegerField(default=0)
    kyc_ocr_match_status = models.CharField(max_length=30, blank=True, default='NOT_RUN')
    kyc_ocr_extracted = models.JSONField(default=dict, blank=True)

    # Informations KYC / familiales recueillies a l'inscription.
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, blank=True, default='')
    marital_status = models.CharField(max_length=30, blank=True, default='')
    occupation = models.CharField(max_length=120, blank=True, default='')
    address = models.CharField(max_length=255, blank=True, default='')
    father_name = models.CharField(max_length=180, blank=True, default='')
    mother_name = models.CharField(max_length=180, blank=True, default='')
    spouse_name = models.CharField(max_length=180, blank=True, default='')
    spouse_phone = models.CharField(max_length=50, blank=True, default='')
    marriage_date = models.DateField(null=True, blank=True)
    children_count = models.PositiveSmallIntegerField(default=0)
    children_names = models.TextField(blank=True, default='')
    dependents_count = models.PositiveSmallIntegerField(default=0)
    education_level = models.CharField(max_length=80, blank=True, default='')
    housing_status = models.CharField(max_length=40, blank=True, default='')
    emergency_contact_name = models.CharField(max_length=180, blank=True, default='')
    emergency_contact_phone = models.CharField(max_length=50, blank=True, default='')
    emergency_contact_relationship = models.CharField(max_length=100, blank=True, default='')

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
    # Store the transaction PIN using Django's password hash format.
    secret_code = models.CharField(max_length=128)

    def set_secret_code(self, raw_code):
        self.secret_code = make_password(str(raw_code))

    def check_secret_code(self, raw_code):
        """Validate a PIN and transparently upgrade legacy plaintext values."""
        raw_code = str(raw_code or '')
        stored = str(self.secret_code or '')
        try:
            identify_hasher(stored)
        except ValueError:
            valid = bool(stored) and stored == raw_code
            if valid:
                self.set_secret_code(raw_code)
                self.save(update_fields=['secret_code'])
            return valid
        return check_password(raw_code, stored)


# Contient les informations de profil associees a un utilisateur.
class Profile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile'
    )
    # Le type permet de distinguer un utilisateur simple, un employe ou un administrateur.
    type = models.CharField(
        max_length=100,
        choices=ProfileType.choices,
        default=ProfileType.USER
    )
    employee_status = models.CharField(
        max_length=50,
        choices=EmployeeStatus.choices,
        blank=True,
        default="",
    )
    employee_payroll_amount = models.FloatField(default=0)
    must_change_password = models.BooleanField(default=False)
    temporary_password_expires_at = models.DateTimeField(null=True, blank=True)
    blacklist_reason = models.TextField(blank=True, default="")
    internal_notes = models.TextField(blank=True, default="")
    is_blocked = models.BooleanField(default=False)
    uses_custom_access = models.BooleanField(default=False)
    access_sections = models.JSONField(default=list, blank=True)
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
        if self.type == ProfileType.AGENT and self.employee_status:
            return get_default_employee_access_sections(self.employee_status)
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

class BiometricCredential(models.Model):
    """WebAuthn credential. No fingerprint/face image is ever stored by EasyWallet."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='biometric_credentials')
    credential_id = models.BinaryField(unique=True)
    public_key = models.BinaryField()
    sign_count = models.PositiveBigIntegerField(default=0)
    name = models.CharField(max_length=100, default='Appareil biométrique')
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.email} - {self.name}"


class AccountSignatory(models.Model):
    """Personne autorisée à signer/valider des opérations sur le compte d'un client."""
    account_owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='account_signatories')
    full_name = models.CharField(max_length=180)
    relationship = models.CharField(max_length=100, blank=True, default='')
    identification_number = models.CharField(max_length=100, blank=True, default='')
    photo = models.ImageField(upload_to='users/signatories/photos/', null=True, blank=True)
    signature_specimen = models.ImageField(upload_to='users/signatures/', null=True, blank=True)
    biometric_credential_id = models.BinaryField(null=True, blank=True, unique=True)
    biometric_public_key = models.BinaryField(null=True, blank=True)
    biometric_sign_count = models.PositiveBigIntegerField(default=0)
    can_deposit = models.BooleanField(default=True)
    can_withdraw = models.BooleanField(default=False)
    can_transfer = models.BooleanField(default=False)
    requires_joint_signature = models.BooleanField(default=False)
    transaction_limit = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_active', 'full_name']

    def __str__(self):
        return f"{self.full_name} -> {self.account_owner.email}"
