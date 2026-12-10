from django.urls import path

from . import api

urlpatterns = [
    path("skills/", api.skill_list, name="skills"),
    path("skills/<uuid:skill_id>/", api.skill_detail, name="skill-detail"),
    path("skills/<uuid:skill_id>/test-run/", api.skill_test_run, name="skill-test-run"),
    path("skill-templates/", api.template_list, name="skill-templates"),
    path(
        "skill-templates/<uuid:template_id>/copy/",
        api.template_copy,
        name="skill-template-copy",
    ),
    path("samples/", api.sample_list, name="samples"),
    path("samples/<uuid:sample_id>/", api.sample_detail, name="sample-detail"),
]
