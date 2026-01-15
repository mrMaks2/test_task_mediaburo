import uuid
from typing import Optional
from django.db import models

class LinkTemplate(models.Model):
    """Модель шаблона для генерации коротких ссылок"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, verbose_name="Название шаблона")
    pattern = models.CharField(max_length=200, verbose_name="Шаблон URL")
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self) -> str:
        return self.name

class ShortLink(models.Model):
    """Модель короткой ссылки"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_url = models.URLField(max_length=2000, verbose_name="Оригинальный URL")
    short_code = models.CharField(max_length=50, unique=True, db_index=True)
    template = models.ForeignKey(LinkTemplate, on_delete=models.SET_NULL, null=True, blank=True)
    template_data = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    
    # Статистика
    clicks_count = models.PositiveIntegerField(default=0)
    last_accessed = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['short_code']),
            models.Index(fields=['created_by', 'created_at']),
        ]
    
    def __str__(self) -> str:
        return f"{self.short_code} -> {self.original_url[:50]}"

class LinkClick(models.Model):
    """Модель для отслеживания кликов по ссылкам"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    short_link = models.ForeignKey(ShortLink, on_delete=models.CASCADE, related_name='clicks')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    referrer = models.URLField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['short_link', 'created_at']),
        ]