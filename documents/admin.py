from django.contrib import admin

from .models import DocumentRequest, DocumentType, StatusLog


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "fee", "processing_label", "is_active", "sort_order")
    list_editable = ("fee", "is_active", "sort_order")
    prepopulated_fields = {"slug": ("name",)}


class StatusLogInline(admin.TabularInline):
    model = StatusLog
    extra = 0
    readonly_fields = ("status", "note", "changed_by", "created_at")
    can_delete = False


@admin.register(DocumentRequest)
class DocumentRequestAdmin(admin.ModelAdmin):
    list_display = ("reference", "document_type", "full_name", "status", "pickup_date", "created_at")
    list_filter = ("status", "document_type")
    search_fields = ("reference", "full_name", "resident__email")
    readonly_fields = ("reference", "created_at", "updated_at")
    inlines = [StatusLogInline]
