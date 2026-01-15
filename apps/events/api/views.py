from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from typing import Dict, Any, List

class EventViewSet(viewsets.ReadOnlyModelViewSet):
    """API для мероприятий"""
    queryset = Event.objects.filter(is_active=True)
    serializer_class = EventSerializer
    
    @action(detail=True, methods=['get'])
    def products(self, request, pk=None) -> Response:
        """Получение продуктов мероприятия с учетом условий"""
        event = self.get_object()
        user = request.user if request.user.is_authenticated else None
        
        # Получаем или создаем корзину
        cart, _ = Cart.objects.get_or_create(
            user=user,
            session_key=request.session.session_key if not user else '',
            event=event
        )
        
        # Получаем продукты с учетом условий
        products = Product.objects.filter(
            event=event,
            is_available=True
        ).select_related('category').order_by('category__order', 'order')
        
        result = []
        for product in products:
            evaluator = ConditionEvaluator(cart, product)
            
            if not evaluator.is_visible():
                continue
            
            product_data = ProductSerializer(product).data
            product_data.update({
                'is_available': evaluator.is_available(),
                'adjusted_price': str(evaluator.get_adjusted_price()),
                'applied_discount': str(evaluator.get_applied_discount()),
            })
            
            result.append(product_data)
        
        return Response(result)

class CartViewSet(viewsets.ModelViewSet):
    """API для управления корзиной"""
    queryset = Cart.objects.all()
    serializer_class = CartSerializer
    
    def get_queryset(self):
        """Получение корзин пользователя"""
        if self.request.user.is_authenticated:
            return Cart.objects.filter(user=self.request.user)
        else:
            return Cart.objects.filter(
                session_key=self.request.session.session_key
            )
    
    @action(detail=True, methods=['post'])
    def add_item(self, request, pk=None) -> Response:
        """Добавление продукта в корзину"""
        cart = self.get_object()
        product_id = request.data.get('product_id')
        quantity = int(request.data.get('quantity', 1))
        
        try:
            product = Product.objects.get(id=product_id, event=cart.event)
        except Product.DoesNotExist:
            return Response(
                {'error': 'Product not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Проверяем доступность
        evaluator = ConditionEvaluator(cart, product)
        if not evaluator.is_available():
            return Response(
                {'error': 'Product is not available'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Добавляем в корзину
        cart_item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            defaults={'quantity': quantity}
        )
        
        if not created:
            cart_item.quantity += quantity
            cart_item.save()
        
        return Response(CartItemSerializer(cart_item).data)
    
    @action(detail=True, methods=['post'])
    def checkout(self, request, pk=None) -> Response:
        """Оформление заказа"""
        cart = self.get_object()
        
        with transaction.atomic():
            # Создаем заказ
            order = Order.objects.create(
                user=request.user,
                event=cart.event,
                cart=cart,
                total_amount=cart.get_total_price(),
                discount_amount=sum(
                    item.applied_discount * item.quantity 
                    for item in cart.items.all()
                ),
                final_amount=cart.get_total_price(),
                email=request.data.get('email'),
                phone=request.data.get('phone', ''),
                full_name=request.data.get('full_name'),
                status='pending'
            )
            
            # Создаем версию заказа
            OrderVersion.objects.create(
                order=order,
                changed_by=request.user,
                action='order_created',
                description='Заказ создан пользователем',
                after_state=OrderSerializer(order).data
            )
            
            # Очищаем корзину
            cart.items.all().delete()
            
            return Response(OrderSerializer(order).data)

class OrderViewSet(viewsets.ModelViewSet):
    """API для управления заказами"""
    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    
    def get_queryset(self):
        """Получение заказов пользователя"""
        if self.request.user.is_authenticated:
            return Order.objects.filter(user=self.request.user)
        return Order.objects.none()
    
    @action(detail=True, methods=['post'])
    def update_status(self, request, pk=None) -> Response:
        """Обновление статуса заказа с версионированием"""
        order = self.get_object()
        new_status = request.data.get('status')
        
        if new_status not in dict(Order.STATUS_CHOICES).keys():
            return Response(
                {'error': 'Invalid status'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        with transaction.atomic():
            # Сохраняем предыдущее состояние
            OrderVersion.objects.create(
                order=order,
                changed_by=request.user,
                action='status_changed',
                description=f'Статус изменен с {order.status} на {new_status}',
                before_state={'status': order.status},
                after_state={'status': new_status}
            )
            
            # Обновляем статус
            order.status = new_status
            order.save()
            
            return Response(OrderSerializer(order).data)