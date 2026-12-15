import os

def credential_pairs():
    """Return primary/fallback credential pairs in deterministic order.

    Numbered variables are the preferred format. Legacy single-pair variables
    stay supported for backward compatibility.
    """
    pairs=[]
    for suffix in ("1","2"):
        user=os.getenv(f"DEVICE_USERNAME{suffix}","").strip()
        password=os.getenv(f"DEVICE_PASSWORD{suffix}","").strip()
        if user and password and (user,password) not in pairs:
            pairs.append((user,password))
    legacy_user=os.getenv("DEVICE_USERNAME","").strip()
    legacy_password=os.getenv("DEVICE_PASSWORD","").strip()
    if legacy_user and legacy_password and (legacy_user,legacy_password) not in pairs:
        pairs.append((legacy_user,legacy_password))
    return pairs
