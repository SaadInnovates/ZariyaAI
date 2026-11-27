from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from apps.accounts.models import User

admin.site.register(User, UserAdmin)
admin.site.site_header = "Zariya administration"
admin.site.site_title = "Zariya admin"
