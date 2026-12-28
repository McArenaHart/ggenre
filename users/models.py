from django.contrib.auth.models import AbstractUser
from django.db import models
from django.conf import settings
from django.db import models
from django.contrib.auth.models import User
from django.utils.timezone import now
from django.utils import timezone
from datetime import timedelta
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator


DEFAULT_FREE_OTP_VOTE_ALLOWANCE = 10


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=now)

    def __str__(self):
        return f"Notification for {self.user.username}: {self.message}"


# Define roles
class Role:
    ADMIN = 'admin'
    ARTIST = 'artist'
    FAN = 'fan'
    CHOICES = [(ADMIN, 'Admin'), (ARTIST, 'Artist'), (FAN, 'Fan')]

class CustomUser(AbstractUser):
    # Role definition: Each user can have one of the roles - Admin, Artist, or Fan
    role = models.CharField(max_length=10, choices=Role.CHOICES, default=Role.FAN)
    # Existing accounts remain valid with no phone number. New registration
    # requires one, while discovery and WhatsApp sharing are opt-in separately.
    phone_number = models.CharField(max_length=16, null=True, blank=True, unique=True)
    phone_discoverable = models.BooleanField(default=False)
    whatsapp_contact_enabled = models.BooleanField(default=False)
    contact_match_window_started_at = models.DateTimeField(null=True, blank=True)
    contact_match_attempts = models.PositiveSmallIntegerField(default=0)

    # Additional profile information
    profile_picture = models.ImageField(upload_to='profile_pictures/', null=True, blank=True)
    bio = models.TextField(null=True, blank=True)
    receive_notifications = models.BooleanField(default=True)
    notify_on_new_content = models.BooleanField(default=True)
    notify_on_artist_updates = models.BooleanField(default=True)
    subscription_expiry = models.DateField(null=True, blank=True)
    wants_to_participate = models.BooleanField(default=False)
    can_download_content = models.BooleanField(default=False)
    has_free_pass = models.BooleanField(default=False)
    is_suspended_by_admin = models.BooleanField(default=False)

    def notify_admin(self):
        """
        Notify admin when an artist wants to participate.
        """
        if self.is_artist():
            admin_user = CustomUser.objects.filter(role=Role.ADMIN).first()
            if not admin_user:
                return

            Notification.objects.create(
                user=admin_user,
                message=f"Artist {self.username} wants to participate."
            )


    # Check if the user has a specific role
    def has_role(self, role):
        return self.role == role

    # Specific checks for the artist role
    def is_artist(self):
        return self.role == Role.ARTIST

    def is_admin(self):
        return self.role == Role.ADMIN

    def is_fan(self):
        return self.role == Role.FAN

    # Method to get the profile picture URL
    def get_profile_picture(self):
        if self.profile_picture:
            return self.profile_picture.url
        else:
            return "/static/img/user.png"

    def __str__(self):
        return self.username
    
    @property
    def can_download(self):
        """Hybrid permission check - role-based with individual override"""
        # Admins and artists can always download
        if self.is_admin():
            return True
        # Fans need explicit permission
        return self.can_download_content


class Follow(models.Model):
    follower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='following')
    following = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='followers')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('follower', 'following')

    def __str__(self):
        return f"{self.follower.username} follows {self.following.username}"
    


class OTP(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE)
    otp_code = models.CharField(max_length=6)
    remaining_votes = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    is_active = models.BooleanField(default=True)
    last_vote_reset_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def use_vote(self):
        """
        Deduct a vote if available.
        """
        if self.is_active and self.remaining_votes > 0:
            self.remaining_votes -= 1
            self.save(update_fields=['remaining_votes', 'updated_at'])
            return True
        return False

    def grant_votes(self, votes=1, regenerate_code=None):
        votes = max(1, int(votes or 1))
        self.remaining_votes += votes
        self.is_active = True
        if regenerate_code:
            self.otp_code = regenerate_code
        self.save(update_fields=['remaining_votes', 'is_active', 'otp_code', 'updated_at'])

    def reset_votes(self, votes=1, regenerate_code=None):
        votes = max(1, int(votes or 1))
        self.remaining_votes = votes
        self.is_active = True
        self.last_vote_reset_at = timezone.now()
        if regenerate_code:
            self.otp_code = regenerate_code
        self.save(update_fields=['remaining_votes', 'is_active', 'last_vote_reset_at', 'otp_code', 'updated_at'])

    def cancel_access(self):
        self.remaining_votes = 0
        self.is_active = False
        self.save(update_fields=['remaining_votes', 'is_active', 'updated_at'])

    def is_expired(self):
        return now() > self.created_at + timedelta(minutes=5)  # OTP expires in 5 minutes

    def clean(self):
        if self.remaining_votes < 0:
            raise ValidationError("Remaining votes cannot be negative")

    def __str__(self):
        status = "active" if self.is_active else "cancelled"
        return f"OTP for {self.user.username} ({self.remaining_votes} votes left, {status})"


class VotingTokenPolicy(models.Model):
    tokens_paused = models.BooleanField(default=False)
    voting_suspended = models.BooleanField(default=False)
    message_retention_hours = models.PositiveSmallIntegerField(default=24)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_voting_token_policies",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Voting Token Policy"
        verbose_name_plural = "Voting Token Policy"

    @classmethod
    def current(cls):
        policy, _ = cls.objects.get_or_create(pk=1)
        return policy

    @classmethod
    def tokens_are_paused(cls):
        return cls.current().tokens_paused

    @classmethod
    def voting_is_suspended(cls):
        return cls.current().voting_suspended

    @classmethod
    def message_retention_ms(cls):
        hours = cls.current().message_retention_hours or 24
        return max(1, min(int(hours), 168)) * 60 * 60 * 1000

    def __str__(self):
        if self.voting_suspended:
            return "Voting suspended"
        status = "paused" if self.tokens_paused else "required"
        return f"Voting tokens {status}; messages retained {self.message_retention_hours}h"


class Announcement(models.Model):
    title = models.CharField(max_length=255)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    expires_at = models.DateTimeField(null=True, blank=True)  # Add expiry field

    def is_active(self):
        return self.expires_at is None or self.expires_at > timezone.now()

    def __str__(self):
        return self.title

class DismissedAnnouncement(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.user.username} dismissed {self.announcement.title}"



class TermsAndConditions(models.Model):
    content = models.TextField()
    version = models.CharField(max_length=20)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, 
                                 on_delete=models.SET_NULL, 
                                 null=True, 
                                 related_name='created_terms')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, 
                                 on_delete=models.SET_NULL, 
                                 null=True, 
                                 related_name='updated_terms')

    class Meta:
        verbose_name_plural = "Terms and Conditions"
        ordering = ['-created_at']
        permissions = [
            ("manage_terms", "Can create, edit, and delete terms and conditions"),
        ]

    def __str__(self):
        return f"Terms v{self.version} ({'Active' if self.is_active else 'Inactive'})"
