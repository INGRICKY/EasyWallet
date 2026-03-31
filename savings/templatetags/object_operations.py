from django import template
from django.db.models import Sum
from django.contrib.auth import get_user_model
from agent.models import AgentInfo
from savings.views import get_plan_day_statuses, sync_plan_balance
# Create your models here.
User = get_user_model()
register = template.Library()


@register.filter
def operations(queryset):
    context = {
            'amount': 0,
            'date': None,
            'count': 0,
            'formatted_amount': '0.00',
        }
    
    if not queryset.exists():
        return context
    
    try:
        # For model querysets, use aggregate functions for efficiency
        if hasattr(queryset, 'model'):
            # Sum all amounts (assuming your model has an 'amount' field)
            total = queryset.aggregate(total=Sum('amount'))['total'] or 0
            count = queryset.count()
            
            # Get latest date (assuming your model has a 'date' field)
            latest = queryset.order_by('-created_at').first()
            latest_date = latest.created_at if latest else None
        
        formatted_amount = "{:.2f}".format(total)
        
        context.update({
            'amount': total,
            'date': latest_date,
            'count': count,
            'formatted_amount': formatted_amount,
        })
        
    except (TypeError, ValueError, AttributeError) as e:
        # Handle potential errors
        pass
        
    return context

@register.filter
def get_agent_info(queryset):
    context = {}
    try:
        meta_data = queryset.meta_data or {}
        agent_info_dict = meta_data.get('agent_info_dict')
        if not agent_info_dict or 'user' not in agent_info_dict:
            return context

        user = User.objects.get(pk=agent_info_dict['user'])
        agent_info = AgentInfo.objects.get(user=user.pk)
        context.update({
            'user': user,
            'proof_url': user.id_document_photo,
        })

    except (TypeError, ValueError, AttributeError, KeyError, User.DoesNotExist, AgentInfo.DoesNotExist):
        pass

    return context


@register.filter
def paid_days_count(plan):
    try:
        sync_plan_balance(plan)
        return len([item for item in get_plan_day_statuses(plan) if item.get('is_paid')])
    except (TypeError, ValueError, AttributeError):
        return 0
