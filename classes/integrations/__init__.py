from .settings import load_integrations, save_integrations
from .netbox import test_netbox
from .gitlab import GitLabClient, GitLabError, publish_run


def test_gitlab(settings):
    try:
        client = GitLabClient(settings.get("url", ""), settings.get("project_id", ""), settings.get("token", ""))
        project = client.get_project()
        return True, f"OK · {project.get('path_with_namespace', project.get('name', 'project'))}"
    except Exception as exc:
        return False, str(exc)


__all__ = ["load_integrations", "save_integrations", "test_netbox", "test_gitlab", "publish_run", "GitLabClient", "GitLabError"]
