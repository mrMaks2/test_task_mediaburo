from celery import shared_task
from typing import List, Dict
import pandas as pd
from openpyxl import Workbook
from io import BytesIO
import qrcode
import qrcode.image.svg
from django.core.files.base import ContentFile

@shared_task
def process_excel_batch(file_content: bytes, user_id: int) -> Dict:
    """Асинхронная обработка Excel-файла с созданием коротких ссылок"""
    from django.contrib.auth import get_user_model
    from shortener.models import ShortLink
    
    User = get_user_model()
    user = User.objects.get(id=user_id)
    
    # Используем pandas для потоковой обработки
    chunks = pd.read_excel(
        BytesIO(file_content), 
        chunksize=1000,  # Обрабатываем по 1000 строк за раз
        engine='openpyxl'
    )
    
    results = []
    for chunk in chunks:
        for _, row in chunk.iterrows():
            original_url = row.get('url')
            if not original_url:
                continue
                
            # Создаем короткую ссылку
            short_link = ShortLink.objects.create(
                original_url=original_url,
                short_code=ShortLinkGenerator.generate_code(original_url),
                created_by=user
            )
            
            results.append({
                'original_url': original_url,
                'short_url': f"https://clck.ru/{short_link.short_code}",
                'short_code': short_link.short_code,
                'id': str(short_link.id)
            })
    
    return {'total_processed': len(results), 'results': results}

@shared_task
def generate_qr_codes(links_data: List[Dict]) -> Dict:
    """Генерация QR-кодов в SVG и PDF форматах"""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from io import BytesIO
    
    results = []
    
    # Генерация SVG QR-кодов
    svg_files = []
    for link in links_data:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(link['short_url'])
        qr.make(fit=True)
        
        # SVG формат
        img_svg = qr.make_image(image_factory=qrcode.image.svg.SvgImage)
        svg_buffer = BytesIO()
        img_svg.save(svg_buffer)
        svg_files.append({
            'filename': f"{link['short_code']}.svg",
            'content': svg_buffer.getvalue()
        })
        
        # Для PDF
        results.append({
            'url': link['short_url'],
            'code': link['short_code']
        })
    
    # Создание PDF с QR-кодами
    pdf_buffer = BytesIO()
    c = canvas.Canvas(pdf_buffer, pagesize=A4)
    y_position = 750
    
    for i, link in enumerate(results):
        if i % 5 == 0 and i > 0:
            c.showPage()
            y_position = 750
        
        # Генерация PNG для PDF
        qr = qrcode.make(link['url'])
        qr_buffer = BytesIO()
        qr.save(qr_buffer, format='PNG')
        
        # Вставка в PDF
        c.drawString(100, y_position + 50, link['code'])
        c.drawImage(qr_buffer, 100, y_position - 100, width=100, height=100)
        y_position -= 150
    
    c.save()
    
    return {
        'svg_files': svg_files,
        'pdf_content': pdf_buffer.getvalue(),
        'pdf_filename': 'qr_codes.pdf'
    }