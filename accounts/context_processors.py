from savings.models import Transaction, Status

def get_notifications_count(request):
    withdrawal_transactions_count = Transaction.objects.filter(meta_data__withdrawal_dict__user=request.user.pk,status=Status.PENDING).count()
    context={
        'withdrawal_transactions_count':withdrawal_transactions_count,
    }
    return context