# EasyWallet — Audit date et heure

- Fuseau applicatif: `America/Port-au-Prince`.
- `USE_TZ = True`: les DateTime sont conservés de façon timezone-aware; l'affichage doit être converti vers l'heure locale.
- Les sorties JSON de plans, dépôts et génération de rapports ont été normalisées avec `timezone.localtime()` afin d'éviter d'afficher l'heure UTC aux utilisateurs.
- Les calculs de date courante utilisent `timezone.localdate()` dans les écrans financiers principaux.
- Les impressions de transaction/livret utilisent l'heure locale avant formatage.

## Règle de développement
Ne pas utiliser `datetime.now()`, `date.today()` ou `datetime.utcnow()` pour l'heure métier. Utiliser `timezone.now()` pour stocker/comparer et `timezone.localtime()` / `timezone.localdate()` pour afficher ou raisonner en date locale.
