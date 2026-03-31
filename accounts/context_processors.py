from savings.models import Transaction, Status, SavingAccount, SavingPlans, TansactionType
from django.db.models import Sum
from savings.views import sync_plan_activation, sync_plan_balance
def get_notifications_count(request):
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {
            'withdrawal_transactions_count': 0,
            'agent_withdrawal_notifications_count': 0,
            'user_solde': 0,
        }

    user_withdrawal_transactions = Transaction.objects.filter(
        type=TansactionType.WITHDRAWAL,
    )
    withdrawal_transactions_count = len([
        transaction_obj for transaction_obj in user_withdrawal_transactions
        if str(transaction_obj.meta_data.get('withdrawal_dict', {}).get('user')) == str(request.user.pk)
        and transaction_obj.status == Status.PENDING
    ]) + Transaction.objects.filter(meta_data__transfer_dict__send_user=request.user.pk,status=Status.PENDING).count()
    agent_withdrawal_notifications_count = len([
        transaction_obj for transaction_obj in user_withdrawal_transactions
        if str(transaction_obj.meta_data.get('withdrawal_dict', {}).get('agent')) == str(request.user.pk)
        and transaction_obj.status == Status.WAITING_VALIDATION
    ])
    plans = SavingPlans.objects.filter(user=request.user.pk, is_end=False)
    for plan in plans:
        sync_plan_balance(plan)
        sync_plan_activation(plan)
    plan_solde = plans.aggregate(solde=Sum('balance'))['solde'] or 0
    account_solde = SavingAccount.objects.filter(user=request.user.pk).aggregate(solde=Sum('amount'))['solde'] or 0
    user_solde = plan_solde + account_solde
    context={
        'withdrawal_transactions_count':withdrawal_transactions_count,
        'agent_withdrawal_notifications_count': agent_withdrawal_notifications_count,
        'user_solde':user_solde,
    }
    return context


# def get_savings_account_amount(request):
#     withdrawal_transactions_count = SavingAccount.objects
#     context={
#         'withdrawal_transactions_count':withdrawal_transactions_count,
#     }
#     return context
