from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from .models import CustomUser, Role, Announcement
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError
import re
from django.contrib.auth.models import User



CustomUser = get_user_model()

class UserRegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True, label="Email")
    password1 = forms.CharField(widget=forms.PasswordInput, label="Password")
    password2 = forms.CharField(widget=forms.PasswordInput, label="Confirm Password")
    
    role = forms.ChoiceField(choices=[choice for choice in Role.CHOICES if choice[0] != Role.ADMIN])
    phone_number = forms.CharField(
        required=True,
        max_length=16,
        help_text="Use international format, for example +263771234567.",
    )
    terms_accepted = forms.BooleanField(required=True, label="I agree to the Terms and Conditions")

    class Meta:
        model = CustomUser
        fields = ['username', 'email', 'password1', 'password2', 'role', 'phone_number']


    def clean_username(self):
        username = self.cleaned_data.get('username')
        if CustomUser.objects.filter(username=username).exists():
            raise forms.ValidationError("Unable to register with the provided details.")
        return username

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if not email:
            return email

        email_exists = CustomUser.objects.filter(email__iexact=email).exists()
        if email_exists:
            raise forms.ValidationError("Unable to register with the provided details.")
        return email

    def clean_phone_number(self):
        number = normalize_phone_number(self.cleaned_data.get("phone_number"))
        if CustomUser.objects.filter(phone_number=number).exists():
            raise ValidationError("Unable to register with the provided details.")
        return number
    
    def clean_terms_accepted(self):
        terms_accepted = self.cleaned_data.get('terms_accepted')
        if not terms_accepted:
            raise ValidationError("You must agree to the Terms and Conditions to sign up.")
        return terms_accepted

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Passwords do not match.")

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = (self.cleaned_data.get("email") or "").strip().lower()
        if commit:
            user.save()
        return user
    


class LoginForm(AuthenticationForm):
    pass




class ProfileUpdateForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput,
        required=False,
        help_text="Leave blank to keep the current password.",
    )

    class Meta:
        model = CustomUser
        fields = [
            'first_name', 'last_name', 'username', 'email', 'phone_number', 'phone_discoverable',
            'whatsapp_contact_enabled', 'profile_picture', 'bio',
        ]

    def clean_phone_number(self):
        value = self.cleaned_data.get("phone_number")
        if not value:
            return None
        normalized = normalize_phone_number(value)
        duplicate = CustomUser.objects.filter(phone_number=normalized).exclude(pk=self.instance.pk).exists()
        if duplicate:
            raise ValidationError("Unable to save this phone number.")
        return normalized

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("phone_number"):
            cleaned["phone_discoverable"] = False
            cleaned["whatsapp_contact_enabled"] = False
        return cleaned

    def clean_profile_picture(self):
        profile_picture = self.cleaned_data.get('profile_picture')
        if profile_picture:
            if profile_picture.size > 2 * 1024 * 1024:  # 2MB limit
                raise ValidationError("Profile picture size must be less than 2MB.")
            if not profile_picture.name.lower().endswith(('.png', '.jpg', '.jpeg')):
                raise ValidationError("Only PNG, JPG, and JPEG formats are allowed.")
        return profile_picture

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if not email:
            return email

        email_exists = (
            CustomUser.objects.filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if email_exists:
            raise ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get('password')
        user.email = (self.cleaned_data.get("email") or "").strip().lower()
        if password:
            user.set_password(password)
        if commit:
            user.save()
        return user


def normalize_phone_number(value):
    value = (value or "").strip()
    if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
        raise ValidationError("Enter a phone number in international format, including + and country code.")
    return value




class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "message"]
        widgets = {
            "message": forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
        }
