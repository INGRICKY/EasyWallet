# middleware.py
from django.shortcuts import redirect
from django.urls import reverse
from django.http import HttpResponseForbidden
class UserTypeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        
        if request.user.is_authenticated:
            protected_paths = {
                '/home': ["USER", "AGENT","SUPERADMIN"],
                '/agent/agent-info/': ["USER", "AGENT","SUPERADMIN"],
                '/agent':  [ "AGENT","SUPERADMIN"],
                '/accounts/admin-space': 'SUPERADMIN' 
            }
            
            current_path = request.path_info
            required_type = None
            
            for path, role in protected_paths.items():
                if path in current_path:  # Changed from exact match to "contains"
                    required_type = role
                    break
            if required_type:
                try:
                    if request.user.profile.type not in required_type:
                       # Store error in session and force logout
                        from django.contrib.auth import logout
                        logout(request)
                        request.session['login_error'] = (
                            "Vous ne disposez pas des privilèges requis. "
                            "Veuillez vous connecter avec le type de compte approprié."
                        )
                        return redirect(reverse('account_login') + f'?next={current_path}')
                except AttributeError:
                    return redirect(reverse('account_login'))
        else:
            request.session['login_error'] = None
        return response