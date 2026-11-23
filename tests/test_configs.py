from app.core.config import settings

print(settings.app_name)
print(type(settings.app_name))

print(settings.debug)
print(type(settings.debug))

print(settings.access_token_expire_minutes)
print(type(settings.access_token_expire_minutes))

print(settings.secret_key == "temporary-development-secret")
