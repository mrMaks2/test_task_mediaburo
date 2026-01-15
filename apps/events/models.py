import uuid
from typing import Optional, List
from django.db import models
from django.contrib.postgres.fields import ArrayField
from decimal import Decimal

class Event(models.Model):
    """Модель события/мероприятия"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=500, verbose_name="Название мероприятия")
    description = models.TextField()
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    location = models.CharField(max_length=500)
    format = models.CharField(max_length=100, choices=[
        ('online', 'Онлайн'),
        ('offline', 'Очно'),
        ('hybrid', 'Гибридный'),
    ])
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['start_date', 'is_active']),
        ]
    
    def __str__(self) -> str:
        return self.title

class ProductCategory(models.Model):
    """Категория продуктов (основные/дополнительные)"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    category_type = models.CharField(max_length=20, choices=[
        ('main', 'Основной'),
        ('additional', 'Дополнительный'),
    ])
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)
    
    class Meta:
        ordering = ['order', 'name']
    
    def __str__(self) -> str:
        return f"{self.name} ({self.get_category_type_display()})"

class Product(models.Model):
    """Товарная позиция"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='products')
    category = models.ForeignKey(ProductCategory, on_delete=models.PROTECT)
    
    # Основная информация
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    current_price = models.DecimalField(max_digits=10, decimal_places=2)
    is_available = models.BooleanField(default=True)
    max_quantity = models.PositiveIntegerField(null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    
    # Условия отображения
    visibility_conditions = models.JSONField(default=dict, blank=True)
    
    # Данные из сайта praesens.ru
    external_id = models.CharField(max_length=100, blank=True)
    original_data = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['category__order', 'order', 'name']
        indexes = [
            models.Index(fields=['event', 'category', 'is_available']),
        ]
    
    def __str__(self) -> str:
        return f"{self.name} - {self.current_price} руб."
    
    def save(self, *args, **kwargs):
        """Автоматическое обновление цены при сохранении"""
        if not self.current_price:
            self.current_price = self.base_price
        super().save(*args, **kwargs)

class ConditionRule(models.Model):
    """Правило условий для продуктов"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    
    # Продукт, к которому применяется правило
    target_product = models.ForeignKey(
        Product, 
        on_delete=models.CASCADE, 
        related_name='condition_rules'
    )
    
    # Тип условия
    condition_type = models.CharField(max_length=50, choices=[
        ('visibility', 'Видимость'),
        ('availability', 'Доступность'),
        ('price_change', 'Изменение цены'),
        ('discount', 'Скидка'),
    ])
    
    # Условие активации (JSON логика)
    activation_logic = models.JSONField()
    
    # Эффект/действие
    effect_config = models.JSONField()
    
    # Приоритет выполнения
    priority = models.PositiveIntegerField(default=0)
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['priority', 'name']
    
    def __str__(self) -> str:
        return f"{self.name} для {self.target_product.name}"

class Cart(models.Model):
    """Корзина пользователя"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, null=True, blank=True)
    session_key = models.CharField(max_length=100, blank=True)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = [['user', 'event'], ['session_key', 'event']]
    
    def get_total_price(self) -> Decimal:
        """Расчет общей стоимости корзины"""
        return sum(
            item.get_total_price() 
            for item in self.items.all()
        )

class CartItem(models.Model):
    """Элемент корзины"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    applied_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['cart', 'product']
    
    def get_total_price(self) -> Decimal:
        """Расчет стоимости позиции"""
        return (self.unit_price - self.applied_discount) * self.quantity
    
    def save(self, *args, **kwargs):
        """Автоматическое применение правил при сохранении"""
        from .services import ConditionEvaluator
        
        if not self.unit_price:
            self.unit_price = self.product.current_price
        
        # Применяем правила условий
        evaluator = ConditionEvaluator(self.cart, self.product)
        self.unit_price = evaluator.get_adjusted_price()
        self.applied_discount = evaluator.get_applied_discount()
        
        super().save(*args, **kwargs)

class Order(models.Model):
    """Заказ пользователя"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('auth.User', on_delete=models.PROTECT)
    event = models.ForeignKey(Event, on_delete=models.PROTECT)
    cart = models.OneToOneField(Cart, on_delete=models.PROTECT)
    
    # Статусы заказа
    STATUS_CHOICES = [
        ('pending', 'В обработке'),
        ('confirmed', 'Подтвержден'),
        ('paid', 'Оплачен'),
        ('cancelled', 'Отменен'),
        ('completed', 'Завершен'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    # Цены и оплата
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    final_amount = models.DecimalField(max_digits=10, decimal_places=2)
    
    # Контактная информация
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    full_name = models.CharField(max_length=200)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['status', 'created_at']),
        ]
    
    def __str__(self) -> str:
        return f"Заказ #{self.id} - {self.user.email}"

class OrderVersion(models.Model):
    """Версия заказа для отслеживания изменений"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='versions')
    
    # Кто внес изменения
    changed_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True)
    
    # Описание изменения
    action = models.CharField(max_length=50)
    description = models.TextField()
    
    # Данные состояния до и после
    before_state = models.JSONField(blank=True, null=True)
    after_state = models.JSONField(blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self) -> str:
        return f"Версия заказа {self.order.id} - {self.action}"