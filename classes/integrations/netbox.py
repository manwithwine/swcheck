from urllib import error, request

from classes.i18n import tr

def test_netbox(settings):
    base = settings.get("url", "").rstrip("/")
    token = settings.get("token", "").strip()
    if not base.startswith(("http://", "https://")) or not token:
        return False, tr("Укажите URL и token.")
    req = request.Request(f"{base}/api/status/", headers={"Authorization": f"Token {token}", "Accept": "application/json"})
    try:
        with request.urlopen(req, timeout=7) as response:
            return response.status < 400, f"HTTP {response.status}"
    except error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except Exception as exc:
        return False, str(exc)
