from django import template
from django.db.models import Sum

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