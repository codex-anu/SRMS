
"""
WSGI config for srms_project project.
"""

import os
import sys
from pathlib import Path

# Add frontend directory to Python import path
FRONTEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FRONTEND_DIR))

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "srms_project.settings"
)

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
