"""Single source of truth for the application version and identity strings."""

__version__ = "3.0.0"

APP_NAME = "WinNet Doctor"
APP_ID = "WinNetDoctor"
AUTHOR = "Andrei Dragusanu"
# Windows taskbar grouping id (must stay stable across releases so pinned icons keep working).
APP_USER_MODEL_ID = f"AndreiDragusanu.{APP_ID}"
REPO_URL = "https://github.com/Kr0t3k/WinNetDoctor"
# Honest User-Agent for every outbound HTTP request made by the app.
USER_AGENT = f"{APP_ID}/{__version__} (+{REPO_URL})"
