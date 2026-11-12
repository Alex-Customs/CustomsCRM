from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from .models import GlobalSettings

def module_required(module_code, message="Этот модуль отключён администратором."):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            try:
                settings_obj = GlobalSettings.objects.first()
                enabled = settings_obj.modules_enabled if settings_obj else []
            except Exception:
                enabled = []
            
            if module_code not in (enabled or []):
                messages.warning(request, message)
                return redirect('dashboard')
            
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator