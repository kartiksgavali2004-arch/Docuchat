from django.urls import path
from . import views

urlpatterns = [
    path("",                                         views.index,           name="index"),
    path("api/key/",                                 views.save_api_key,    name="save_api_key"),
    path("api/sessions/create/",                     views.create_session,  name="create_session"),
    path("api/sessions/<uuid:session_id>/rename/",   views.rename_session,  name="rename_session"),
    path("api/sessions/<uuid:session_id>/delete/",   views.delete_session,  name="delete_session"),
    path("session/<uuid:session_id>/",               views.chat_view,       name="chat"),
    path("session/<uuid:session_id>/upload/",        views.upload_pdfs,     name="upload_pdfs"),
    path("session/<uuid:session_id>/message/",       views.send_message,    name="send_message"),
    path("session/<uuid:session_id>/clear/",         views.clear_chat,      name="clear_chat"),
    path("session/<uuid:session_id>/doc/<int:doc_id>/delete/", views.delete_document, name="delete_document"),
]
