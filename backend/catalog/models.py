from django.db import models


class Mess(models.Model):
    """A hostel mess. Stage 2 needs it as the target of `User.mess`; stage 3 adds its API."""

    name = models.CharField(max_length=100)
    hostel_name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "messes"

    def __str__(self):
        return self.name
