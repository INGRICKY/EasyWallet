from django.shortcuts import render

# Create your views here.
def deposit_view(request):
    return render(request,'agent/deposit.html')
