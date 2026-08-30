# EasyWallet V15 - Verification KYC des pieces

Le controle local valide: recto + verso obligatoires, fichier image lisible, resolution minimale, contraste/detail, dates emission/expiration et expiration par rapport a la date serveur.

Statuts: `VALIDATED`, `MANUAL_REVIEW`, `PENDING`. Une piece expiree bloque la creation automatique.

Important: l'analyse d'image locale est un controle de qualite/coherence, pas une preuve d'authenticite legale. Une validation d'authenticite necessite une source officielle ou un fournisseur KYC agree. Les cas faibles restent en revue manuelle.
