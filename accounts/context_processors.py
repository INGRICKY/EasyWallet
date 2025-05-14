from savings.models import Transaction, Status, SavingAccount

def get_notifications_count(request):
    withdrawal_transactions_count = Transaction.objects.filter(meta_data__withdrawal_dict__user=request.user.pk,status=Status.PENDING).count() +  Transaction.objects.filter(meta_data__transfer_dict__send_user=request.user.pk,status=Status.PENDING).count()
    context={
        'withdrawal_transactions_count':withdrawal_transactions_count,
    }
    return context


# def get_savings_account_amount(request):
#     withdrawal_transactions_count = SavingAccount.objects
#     context={
#         'withdrawal_transactions_count':withdrawal_transactions_count,
#     }
#     return context