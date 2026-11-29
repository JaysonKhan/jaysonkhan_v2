from django.db import models

class ContactMessage(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    # Who sent it, when they were signed in (interactions.identity): a Telegram visitor or a Google
    # account. Whatever name and contact they typed, the message stays tied to that identity.
    telegram = models.ForeignKey('telegram.TelegramEntity', models.SET_NULL, null=True, blank=True,
                                 related_name='contact_messages')
    account = models.ForeignKey('livebridge.Account', models.SET_NULL, null=True, blank=True,
                                related_name='contact_messages')
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['-created_at', 'is_read'],
                         name='contact_date_read'),
        ]

    def __str__(self):
        return f"Message from {self.name} - {self.subject}"
