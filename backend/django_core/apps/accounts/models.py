from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Custom user model, created at project start (Django best practice) so fields can be added later."""
