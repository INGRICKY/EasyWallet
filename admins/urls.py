from django.urls import path, reverse, include
from . import views

urlpatterns = [
    # DISPLAY list
    path('pocket/', views.pocket_list, name='pocket_list'),
    path('user/', views.user_list, name='user_list'),
    path('user/<int:user_id>/', views.user_detail, name='admin_user_detail'),
    path('agent/', views.agent_list, name='agent_list'),
    path('transaction/', views.transaction_list, name='transaction_list'), 


    path('create_pocket/', views.create_pocket, name='create_pocket'),
    path('fund_pocket/', views.fund_pocket, name='fund_pocket'),
    path('plans/', views.manage_plan_configurations, name='manage_plan_configurations'),
    path('home-banners/', views.manage_home_banners, name='manage_home_banners'),
    path('home-banners/<int:pk>/delete/', views.delete_home_banner, name='delete_home_banner'),
    path('settings/', views.site_settings_view, name='site_settings'),
    
    path('report/', views.report_list, name='report_list'),
    path('notifications/', views.notifications_view, name='admin_notifications'),

]




