from django.urls import path

from . import api

urlpatterns = [
    path("mail/mailboxes/", api.mailbox_list, name="mailboxes"),
    path("mail/connect/", api.connect, name="mail-connect"),
    path("mail/imap/", api.imap_connect, name="mail-imap-connect"),
    path("mail/imap/guess/", api.imap_guess, name="mail-imap-guess"),
    path("mail/mailboxes/<uuid:mailbox_id>/", api.mailbox_detail, name="mailbox-detail"),
    path("mail/mailboxes/<uuid:mailbox_id>/sync/", api.mailbox_sync, name="mailbox-sync"),
    path("mail/messages/", api.message_list, name="mail-messages"),
    path("mail/messages/<uuid:message_id>/", api.message_detail, name="mail-message-detail"),
    path("mail/messages/<uuid:message_id>/draft/", api.draft_reply, name="mail-draft-reply"),
    path("mail/summary/", api.summary, name="mail-summary"),
    path("mail/drafts/<uuid:draft_id>/", api.draft_detail, name="mail-draft-detail"),
    path("mail/drafts/<uuid:draft_id>/send/", api.draft_send, name="mail-draft-send"),
]
