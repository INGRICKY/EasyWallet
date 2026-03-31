from django.shortcuts import render


def _render_error(request, status_code, title, message):
    return render(
        request,
        "errors/error_page.html",
        {
            "error_code": status_code,
            "error_title": title,
            "error_message": message,
        },
        status=status_code,
    )


def bad_request(request, exception=None):
    return _render_error(
        request,
        400,
        "Requete invalide",
        "La requete envoyee ne peut pas etre traitee pour le moment.",
    )


def permission_denied(request, exception=None):
    return _render_error(
        request,
        403,
        "Acces refuse",
        "Vous n'avez pas l'autorisation d'acceder a cette page.",
    )


def page_not_found(request, exception=None):
    return _render_error(
        request,
        404,
        "Page introuvable",
        "La page demandee n'existe pas ou a ete deplacee.",
    )


def server_error(request):
    return _render_error(
        request,
        500,
        "Erreur interne",
        "Une erreur inattendue est survenue. Veuillez reessayer plus tard.",
    )


def csrf_failure(request, reason=""):
    return _render_error(
        request,
        403,
        "Session ou formulaire invalide",
        "Le formulaire a expire ou la verification de securite a echoue. Rechargez la page puis reessayez.",
    )
