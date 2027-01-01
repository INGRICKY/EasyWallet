from django.db.models import CharField, Count, Q, Sum
from django.db.models.fields.json import KeyTextTransform, KeyTransform
from django.db.models.functions import Cast

from savings.models import Transaction, Status, SavingPlans, TansactionType
from savings.views import sync_plan_activation, sync_plan_balance


def get_notifications_count(request):
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {
            'withdrawal_transactions_count': 0,
            'agent_withdrawal_notifications_count': 0,
            'user_solde': 0,
        }

    # Keep the previous str(payload_id) matching semantics for withdrawals:
    # JSON may contain either a numeric ID or a string ID. The transfer lookup
    # intentionally retains its original exact JSON comparison.
    user_pk = request.user.pk
    withdrawal = Q(type=TansactionType.WITHDRAWAL)
    counts = (
        Transaction.objects.filter(status__in=[Status.PENDING, Status.WAITING_VALIDATION])
        .annotate(
            withdrawal_user_text=Cast(
                KeyTextTransform("user", KeyTransform("withdrawal_dict", "meta_data")),
                output_field=CharField(),
            ),
            withdrawal_agent_text=Cast(
                KeyTextTransform("agent", KeyTransform("withdrawal_dict", "meta_data")),
                output_field=CharField(),
            ),
        )
        .aggregate(
            user_withdrawals=Count(
                "pk", filter=withdrawal & Q(status=Status.PENDING, withdrawal_user_text=str(user_pk))
            ),
            pending_transfers=Count(
                "pk", filter=Q(status=Status.PENDING, meta_data__transfer_dict__send_user=user_pk)
            ),
            agent_withdrawals=Count(
                "pk", filter=withdrawal & Q(
                    status=Status.WAITING_VALIDATION, withdrawal_agent_text=str(user_pk)
                )
            ),
        )
    )
    withdrawal_transactions_count = counts["user_withdrawals"] + counts["pending_transfers"]
    agent_withdrawal_notifications_count = counts["agent_withdrawals"]

    plans = SavingPlans.objects.filter(user=request.user.pk, is_end=False)
    for plan in plans:
        sync_plan_balance(plan)
        sync_plan_activation(plan)
    plan_solde = plans.aggregate(solde=Sum('balance'))['solde'] or 0
    user_solde = plan_solde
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
