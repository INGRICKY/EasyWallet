from savings.models import Transaction, Status, SavingAccount, SavingPlans
from django.db.models import Sum
def get_notifications_count(request):
    withdrawal_transactions_count = Transaction.objects.filter(meta_data__withdrawal_dict__user=request.user.pk,status=Status.PENDING).count() +  Transaction.objects.filter(meta_data__transfer_dict__send_user=request.user.pk,status=Status.PENDING).count()
    user_solde = []
    user_solde = SavingPlans.objects.filter(user=request.user.pk, is_end=False).aggregate(solde=Sum('balance'))['solde'] + SavingAccount.objects.filter(user=request.user.pk).aggregate(solde=Sum('amount'))['solde'] if SavingPlans.objects.filter(user=request.user.pk, is_end=False) else 0
    context={
        'withdrawal_transactions_count':withdrawal_transactions_count,
        'user_solde':user_solde,
    }
    return context


# def get_savings_account_amount(request):
#     withdrawal_transactions_count = SavingAccount.objects
#     context={
#         'withdrawal_transactions_count':withdrawal_transactions_count,
#     }
#     return context