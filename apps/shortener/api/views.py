from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser
from django.http import FileResponse
from typing import Dict, Any

class ShortLinkViewSet(viewsets.ModelViewSet):
    """API для управления короткими ссылками"""
    queryset = ShortLink.objects.all()
    serializer_class = ShortLinkSerializer
    parser_classes = [MultiPartParser]
    
    @action(detail=False, methods=['post'])
    def bulk_create(self, request) -> Response:
        """Массовое создание ссылок из Excel-файла"""
        excel_file = request.FILES.get('file')
        if not excel_file:
            return Response(
                {'error': 'Excel file required'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Асинхронная обработка
        task = process_excel_batch.delay(
            excel_file.read(),
            request.user.id
        )
        
        return Response({'task_id': task.id}, status=status.HTTP_202_ACCEPTED)
    
    @action(detail=True, methods=['get'])
    def statistics(self, request, pk=None) -> Response:
        """Получение статистики по ссылке"""
        link = self.get_object()
        
        # Базовая статистика
        stats = {
            'total_clicks': link.clicks_count,
            'last_accessed': link.last_accessed,
            'created_at': link.created_at,
        }
        
        # Детальная статистика по дням (если нужно)
        clicks_by_day = LinkClick.objects.filter(
            short_link=link
        ).extra({
            'date': "DATE(created_at)"
        }).values('date').annotate(
            count=models.Count('id')
        ).order_by('-date')[:30]
        
        stats['clicks_by_day'] = list(clicks_by_day)
        
        return Response(stats)
    
    @action(detail=False, methods=['post'])
    def generate_qr_batch(self, request) -> Response:
        """Генерация QR-кодов для набора ссылок"""
        link_ids = request.data.get('link_ids', [])
        if not link_ids:
            return Response(
                {'error': 'Link IDs required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        links = ShortLink.objects.filter(id__in=link_ids)
        links_data = [
            {
                'short_url': f"https://clck.ru/{link.short_code}",
                'short_code': link.short_code
            }
            for link in links
        ]
        
        task = generate_qr_codes.delay(links_data)
        
        return Response(
            {'task_id': task.id, 'message': 'QR generation started'},
            status=status.HTTP_202_ACCEPTED
        )

class LinkTemplateViewSet(viewsets.ModelViewSet):
    """API для управления шаблонами ссылок"""
    queryset = LinkTemplate.objects.all()
    serializer_class = LinkTemplateSerializer
    
    @action(detail=True, methods=['post'])
    def generate_url(self, request, pk=None) -> Response:
        """Генерация URL по шаблону с данными"""
        template = self.get_object()
        data = request.data.get('data', {})
        
        try:
            generated_url = template.pattern.format(**data)
            return Response({'url': generated_url})
        except KeyError as e:
            return Response(
                {'error': f'Missing data key: {e}'},
                status=status.HTTP_400_BAD_REQUEST
            )