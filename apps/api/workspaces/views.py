from django.shortcuts import get_object_or_404
from rest_framework.generics import ListAPIView, RetrieveAPIView

from .models import Membership, Workspace
from .serializers import MemberSerializer, WorkspaceSerializer


class WorkspaceList(ListAPIView):
    serializer_class = WorkspaceSerializer

    def get_queryset(self):
        return Workspace.objects.for_user(self.request.user).prefetch_related("memberships")


class WorkspaceDetail(RetrieveAPIView):
    serializer_class = WorkspaceSerializer

    def get_queryset(self):
        return Workspace.objects.for_user(self.request.user).prefetch_related("memberships")


class MemberList(ListAPIView):
    serializer_class = MemberSerializer

    def get_queryset(self):
        # 404 (not 403) when the workspace is not the caller's: no existence leak.
        ws = get_object_or_404(Workspace.objects.for_user(self.request.user), pk=self.kwargs["pk"])
        return Membership.objects.filter(workspace=ws).select_related("user")
