import pytest
from django.urls import reverse
from rest_framework.test import APIClient
from apps.shortener.models import ShortLink
from typing import Dict

@pytest.mark.django_db
class TestShortLinkAPI:
    
    def test_create_short_link(self):
        """Тест создания короткой ссылки"""
        client = APIClient()
        url = reverse('shortlink-list')
        
        data = {
            'original_url': 'https://example.com/very/long/url/that/needs/shortening',
        }
        
        response = client.post(url, data, format='json')
        
        assert response.status_code == 201
        assert 'short_code' in response.data
        assert ShortLink.objects.count() == 1
    
    def test_redirect_short_link(self):
        """Тест редиректа по короткой ссылке"""
        short_link = ShortLink.objects.create(
            original_url='https://example.com',
            short_code='test123'
        )
        
        client = APIClient()
        url = reverse('redirect-short-link', kwargs={'short_code': 'test123'})
        
        response = client.get(url)
        
        assert response.status_code == 302
        assert response.url == 'https://example.com'
        
        # Проверка увеличения счетчика кликов
        short_link.refresh_from_db()
        assert short_link.clicks_count == 1
    
    def test_bulk_create_from_excel(self, tmp_excel_file):
        """Тест массового создания ссылок из Excel"""
        client = APIClient()
        url = reverse('shortlink-bulk-create')
        
        with open(tmp_excel_file, 'rb') as f:
            response = client.post(url, {'file': f}, format='multipart')
        
        assert response.status_code == 202
        assert 'task_id' in response.data

# tests/test_events.py
@pytest.mark.django_db
class TestEventSystem:
    
    def test_product_visibility_conditions(self):
        """Тест условий видимости продуктов"""
        from events.services import ConditionEvaluator
        from events.models import Event, Product, Cart
        
        # Создаем тестовые данные
        event = Event.objects.create(
            title='Test Event',
            format='online'
        )
        
        main_product = Product.objects.create(
            event=event,
            name='Main Product',
            base_price=1000,
            current_price=1000,
            category_type='main'
        )
        
        additional_product = Product.objects.create(
            event=event,
            name='Additional Product',
            base_price=500,
            current_price=500,
            category_type='additional',
            visibility_conditions={
                'requires_main_product': True
            }
        )
        
        cart = Cart.objects.create(event=event)
        
        # Проверяем видимость без основного продукта
        evaluator = ConditionEvaluator(cart, additional_product)
        assert not evaluator.is_visible()
        
        # Добавляем основной продукт
        cart.items.create(product=main_product, quantity=1)
        
        # Теперь дополнительный продукт должен быть видимым
        evaluator = ConditionEvaluator(cart, additional_product)
        assert evaluator.is_visible()
    
    def test_price_discount_condition(self):
        """Тест условий скидок на цену"""
        from events.services import ConditionEvaluator
        from events.models import Event, Product, Cart, ConditionRule
        
        event = Event.objects.create(title='Test Event')
        
        product = Product.objects.create(
            event=event,
            name='Test Product',
            base_price=1000,
            current_price=1000
        )
        
        # Создаем правило скидки
        ConditionRule.objects.create(
            name='Bulk Discount',
            target_product=product,
            condition_type='discount',
            activation_logic={
                'conditions': [{
                    'type': 'quantity_range',
                    'product_id': str(product.id),
                    'min_quantity': 2
                }]
            },
            effect_config={
                'type': 'percentage_discount',
                'percentage': 10
            }
        )
        
        cart = Cart.objects.create(event=event)
        
        # Проверяем цену без скидки (1 шт)
        cart_item = cart.items.create(product=product, quantity=1)
        assert cart_item.unit_price == 1000
        
        # Проверяем цену со скидкой (2 шт)
        cart_item.quantity = 2
        cart_item.save()
        
        # Цена должна быть с 10% скидкой
        expected_price = 1000 * 0.9
        assert cart_item.unit_price == expected_price