import hashlib
import base64
from typing import Optional
from urllib.parse import urlparse

class ShortLinkGenerator:
    """Сервис для генерации коротких ссылок"""
    
    @staticmethod
    def generate_code(url: str, length: int = 8) -> str:
        """Генерация короткого кода на основе хеша URL"""
        # Создаем MD5 хеш от URL
        url_hash = hashlib.md5(url.encode('utf-8')).digest()
        
        # Конвертируем в base64 и удаляем нежелательные символы
        encoded = base64.urlsafe_b64encode(url_hash).decode('utf-8')
        encoded = encoded.rstrip('=')
        
        # Возвращаем первые length символов
        return encoded[:length]
    
    @staticmethod
    def generate_from_template(template: str, data: dict) -> str:
        """Генерация URL по шаблону с данными"""
        return template.format(**data)