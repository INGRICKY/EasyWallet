from django.urls import path, reverse, include
from . import views

urlpatterns = [
    # DISPLAY list
    path('pocket/', views.pocket_list, name='pocket_list'),
    path('user/', views.user_list, name='user_list'),
    path('agent/', views.agent_list, name='agent_list'),
    path('transaction/', views.transaction_list, name='transaction_list'), 
<<<<<<< HEAD
    path('create_pocket/', views.create_pocket, name='create_pocket'),
=======
    
    path('report/', views.report_list, name='report_list'),
    path('create_pocket/', views.create_pocket, name='create_pocket'),
    path('notifications/', views.notifications_view, name='admin_notifications'),
>>>>>>> feature-home
]




