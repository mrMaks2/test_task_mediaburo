from django.contrib import admin
from django.utils.html import format_html
from .models import ShortLink, LinkTemplate, LinkClick

@admin.register(ShortLink)
class ShortLinkAdmin(admin.ModelAdmin):
    list_display = ['short_code_display', 'original_url_truncated', 
                   'clicks_count', 'created_at', 'is_active']
    list_filter = ['is_active', 'created_at', 'template']
    search_fields = ['original_url', 'short_code']
    readonly_fields = ['clicks_count', 'last_accessed']
    actions = ['export_to_excel']
    
    def short_code_display(self, obj):
        return format_html('<a href="/{}">{}</a>', obj.short_code, obj.short_code)
    
    def original_url_truncated(self, obj):
        return obj.original_url[:50] + '...' if len(obj.original_url) > 50 else obj.original_url
    
    def export_to_excel(self, request, queryset):
        """Экспорт выбранных ссылок в Excel"""
        import pandas as pd
        from django.http import HttpResponse
        
        data = []
        for link in queryset:
            data.append({
                'Original URL': link.original_url,
                'Short URL': f"https://clck.ru/{link.short_code}",
                'Clicks': link.clicks_count,
                'Created': link.created_at,
                'Active': 'Yes' if link.is_active else 'No'
            })
        
        df = pd.DataFrame(data)
        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = 'attachment; filename=short_links.xlsx'
        df.to_excel(response, index=False)
        return response

@admin.register(LinkTemplate)
class LinkTemplateAdmin(admin.ModelAdmin):
    list_display = ['name', 'pattern', 'created_at']
    search_fields = ['name', 'pattern']