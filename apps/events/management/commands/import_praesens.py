from django.core.management.base import BaseCommand
from typing import Dict, List, Optional
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

class Command(BaseCommand):
    """Команда для импорта данных с сайта praesens.ru"""
    
    help = 'Import event data from praesens.ru'
    
    def handle(self, *args, **options):
        base_url = 'https://praesens.ru/events/all-R/aig/sochi/'
        
        self.stdout.write(f'Importing data from {base_url}')
        
        try:
            response = requests.get(base_url)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Парсинг основной информации о мероприятии
            event_data = self._parse_event_data(soup)
            
            # Создание или обновление мероприятия
            event, created = self._create_or_update_event(event_data)
            
            if created:
                self.stdout.write(
                    self.style.SUCCESS(f'Created new event: {event.title}')
                )
            else:
                self.stdout.write(
                    self.style.SUCCESS(f'Updated existing event: {event.title}')
                )
            
            # Парсинг продуктов
            products_data = self._parse_products_data(soup)
            
            # Создание продуктов
            created_count = 0
            updated_count = 0
            
            for product_data in products_data:
                product, created = self._create_or_update_product(event, product_data)
                
                if created:
                    created_count += 1
                else:
                    updated_count += 1
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'Products: {created_count} created, {updated_count} updated'
                )
            )
            
        except requests.RequestException as e:
            self.stdout.write(
                self.style.ERROR(f'Failed to fetch data: {e}')
            )
    
    def _parse_event_data(self, soup: BeautifulSoup) -> Dict:
        """Парсинг данных о мероприятии"""
        event_data = {}
        
        # Извлечение заголовка
        title_element = soup.find('h1')
        if title_element:
            event_data['title'] = title_element.text.strip()
        
        # Извлечение описания
        description_elements = soup.find_all('p')
        event_data['description'] = ' '.join(
            p.text.strip() for p in description_elements[:3]
        )
        
        # Извлечение дат
        date_text = None
        for element in soup.find_all(['p', 'div']):
            if 'сентября' in element.text or '2026' in element.text:
                date_text = element.text.strip()
                break
        
        event_data['date_text'] = date_text or '4–7 сентября 2026 года'
        
        # Извлечение формата
        for element in soup.find_all(['p', 'div']):
            if 'Формат:' in element.text:
                format_text = element.text.replace('Формат:', '').strip()
                event_data['format'] = format_text
                break
        
        return event_data
    
    def _parse_products_data(self, soup: BeautifulSoup) -> List[Dict]:
        """Парсинг данных о продуктах"""
        products = []
        
        # Поиск секций с продуктами
        # Это примерная логика - на реальном сайте потребуется адаптация
        sections = soup.find_all(['section', 'div'], class_=lambda x: x and 'price' in x.lower())
        
        for section in sections:
            # Парсинг основных продуктов (форматы участия)
            if 'участи' in section.text.lower():
                products.extend(self._parse_main_products(section))
            
            # Парсинг дополнительных продуктов
            elif 'дополнительн' in section.text.lower() or 'спецпроект' in section.text.lower():
                products.extend(self._parse_additional_products(section))
        
        return products
    
    def _parse_main_products(self, section) -> List[Dict]:
        """Парсинг основных продуктов"""
        products = []
        
        # Пример: "ОЧНО Базовый пакет" - 0,00 руб.
        # На реальном сайте потребуется более сложный парсинг
        price_elements = section.find_all(text=lambda x: 'руб' in x.lower() if x else False)
        
        for price_text in price_elements:
            # Поиск названия рядом с ценой
            product_name = self._find_product_name_near_price(price_text)
            
            if product_name:
                products.append({
                    'name': product_name,
                    'description': f'Основной пакет участия: {product_name}',
                    'base_price': self._extract_price(price_text),
                    'category_type': 'main',
                })
        
        return products
    
    def _parse_additional_products(self, section) -> List[Dict]:
        """Парсинг дополнительных продуктов"""
        products = []
        
        # Логика парсинга дополнительных продуктов
        # На реальном сайте будет специфичная структура
        product_items = section.find_all(['li', 'div'], class_=lambda x: x and 'product' in x.lower())
        
        for item in product_items:
            name_element = item.find(['h3', 'h4', 'strong'])
            price_element = item.find(text=lambda x: 'руб' in x.lower() if x else False)
            
            if name_element and price_element:
                products.append({
                    'name': name_element.text.strip(),
                    'description': item.text.strip(),
                    'base_price': self._extract_price(price_element),
                    'category_type': 'additional',
                })
        
        return products
    
    def _find_product_name_near_price(self, price_text) -> Optional[str]:
        """Поиск названия продукта рядом с ценой"""
        # Упрощенная логика - на реальном сайте нужен более точный парсинг
        parent = price_text.parent
        siblings = parent.find_all(text=True)
        
        for sibling in siblings:
            if sibling != price_text and len(sibling.strip()) > 3:
                return sibling.strip()
        
        return None
    
    def _extract_price(self, text: str) -> Decimal:
        """Извлечение цены из текста"""
        import re
        
        # Поиск чисел с десятичными разделителями
        matches = re.findall(r'[\d\s]+[,.]\d{2}', text)
        
        if matches:
            price_str = matches[0].replace(',', '.').replace(' ', '')
            return Decimal(price_str)
        
        return Decimal('0')
    
    def _create_or_update_event(self, data: Dict) -> tuple:
        """Создание или обновление мероприятия"""
        from events.models import Event
        
        defaults = {
            'description': data.get('description', ''),
            'format': self._parse_format(data.get('format', '')),
        }
        
        event, created = Event.objects.update_or_create(
            title=data['title'],
            defaults=defaults
        )
        
        return event, created
    
    def _create_or_update_product(self, event, data: Dict) -> tuple:
        """Создание или обновление продукта"""
        from events.models import Product, ProductCategory
        
        # Получаем или создаем категорию
        category, _ = ProductCategory.objects.get_or_create(
            name=data.get('category_name', 'Основные'),
            defaults={
                'category_type': data['category_type'],
                'description': f'Категория {data["category_type"]} продуктов',
            }
        )
        
        # Создаем или обновляем продукт
        product, created = Product.objects.update_or_create(
            event=event,
            name=data['name'],
            defaults={
                'category': category,
                'description': data.get('description', ''),
                'base_price': data['base_price'],
                'current_price': data['base_price'],
                'original_data': data,
            }
        )
        
        return product, created
    
    def _parse_format(self, format_text: str) -> str:
        """Парсинг формата мероприятия"""
        format_text = format_text.lower()
        
        if 'онлайн' in format_text and 'очно' in format_text:
            return 'hybrid'
        elif 'онлайн' in format_text:
            return 'online'
        elif 'очно' in format_text:
            return 'offline'
        
        return 'offline'