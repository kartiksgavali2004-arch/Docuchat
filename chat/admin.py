from django.contrib import admin
from .models import ChatSession, UploadedDocument, Message

@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ["name", "created_at", "updated_at"]

@admin.register(UploadedDocument)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ["original_name", "session", "chunk_count", "uploaded_at"]

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["role", "session", "created_at"]
    list_filter  = ["role"]
