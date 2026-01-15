from typing import Dict, List, Optional, Any
from decimal import Decimal
import json

class ConditionEvaluator:
    """Оценщик условий для продуктов"""
    
    def __init__(self, cart: 'Cart', product: 'Product'):
        self.cart = cart
        self.product = product
        self.cart_products = [item.product for item in cart.items.all()]
    
    def evaluate_condition(self, condition: Dict) -> bool:
        """Оценка условия на основе логики"""
        condition_type = condition.get('type')
        
        if condition_type == 'requires_product':
            return self._evaluate_requires_product(condition)
        elif condition_type == 'excludes_product':
            return self._evaluate_excludes_product(condition)
        elif condition_type == 'quantity_range':
            return self._evaluate_quantity_range(condition)
        elif condition_type == 'price_threshold':
            return self._evaluate_price_threshold(condition)
        elif condition_type == 'custom_logic':
            return self._evaluate_custom_logic(condition)
        
        return True
    
    def _evaluate_requires_product(self, condition: Dict) -> bool:
        """Проверка наличия требуемого продукта в корзине"""
        required_product_id = condition.get('product_id')
        if not required_product_id:
            return True
        
        return any(
            str(item.product.id) == required_product_id 
            for item in self.cart.items.all()
        )
    
    def _evaluate_excludes_product(self, condition: Dict) -> bool:
        """Проверка отсутствия исключающего продукта"""
        excluded_product_id = condition.get('product_id')
        if not excluded_product_id:
            return True
        
        return not any(
            str(item.product.id) == excluded_product_id 
            for item in self.cart.items.all()
        )
    
    def _evaluate_quantity_range(self, condition: Dict) -> bool:
        """Проверка диапазона количества"""
        min_qty = condition.get('min_quantity', 0)
        max_qty = condition.get('max_quantity', float('inf'))
        
        total_quantity = sum(
            item.quantity 
            for item in self.cart.items.all() 
            if str(item.product.id) == condition.get('product_id', '')
        )
        
        return min_qty <= total_quantity <= max_qty
    
    def _evaluate_price_threshold(self, condition: Dict) -> bool:
        """Проверка порога стоимости"""
        min_price = Decimal(str(condition.get('min_price', 0)))
        max_price = Decimal(str(condition.get('max_price', float('inf'))))
        
        cart_total = self.cart.get_total_price()
        return min_price <= cart_total <= max_price
    
    def _evaluate_custom_logic(self, condition: Dict) -> bool:
        """Оценка пользовательской логики (может быть расширена)"""
        logic = condition.get('logic', '')
        # Здесь может быть более сложная логика оценки
        return bool(logic)
    
    def get_adjusted_price(self) -> Decimal:
        """Получение скорректированной цены с учетом условий"""
        base_price = self.product.current_price
        
        # Получаем активные правила для продукта
        rules = ConditionRule.objects.filter(
            target_product=self.product,
            condition_type__in=['price_change', 'discount'],
            is_active=True
        ).order_by('priority')
        
        adjusted_price = base_price
        
        for rule in rules:
            # Проверяем условие активации
            if self._evaluate_rule_conditions(rule):
                # Применяем эффект
                adjusted_price = self._apply_rule_effect(rule, adjusted_price)
        
        return adjusted_price
    
    def _evaluate_rule_conditions(self, rule: 'ConditionRule') -> bool:
        """Оценка условий правила"""
        conditions = rule.activation_logic.get('conditions', [])
        
        # Поддерживаем AND логику (все условия должны быть истинными)
        for condition in conditions:
            if not self.evaluate_condition(condition):
                return False
        
        return True
    
    def _apply_rule_effect(self, rule: 'ConditionRule', current_price: Decimal) -> Decimal:
        """Применение эффекта правила"""
        effect_type = rule.effect_config.get('type')
        
        if effect_type == 'fixed_price':
            return Decimal(str(rule.effect_config.get('price', current_price)))
        
        elif effect_type == 'percentage_discount':
            discount_percent = Decimal(str(rule.effect_config.get('percentage', 0)))
            discount_amount = current_price * (discount_percent / 100)
            return current_price - discount_amount
        
        elif effect_type == 'fixed_discount':
            discount_amount = Decimal(str(rule.effect_config.get('amount', 0)))
            return current_price - discount_amount
        
        elif effect_type == 'multiplier':
            multiplier = Decimal(str(rule.effect_config.get('multiplier', 1)))
            return current_price * multiplier
        
        return current_price
    
    def is_available(self) -> bool:
        """Проверка доступности продукта"""
        # Проверяем правила блокировки
        blocking_rules = ConditionRule.objects.filter(
            target_product=self.product,
            condition_type='availability',
            is_active=True
        )
        
        for rule in blocking_rules:
            if self._evaluate_rule_conditions(rule):
                # Если правило активировано и блокирует продукт
                if rule.effect_config.get('action') == 'block':
                    return False
        
        return self.product.is_available
    
    def is_visible(self) -> bool:
        """Проверка видимости продукта"""
        # Проверяем правила видимости
        visibility_rules = ConditionRule.objects.filter(
            target_product=self.product,
            condition_type='visibility',
            is_active=True
        )
        
        for rule in visibility_rules:
            if self._evaluate_rule_conditions(rule):
                # Если правило активировано и скрывает продукт
                if rule.effect_config.get('action') == 'hide':
                    return False
        
        return True
    
    def get_applied_discount(self) -> Decimal:
        """Получение примененной скидки"""
        base_price = self.product.current_price
        adjusted_price = self.get_adjusted_price()
        return max(base_price - adjusted_price, Decimal('0'))