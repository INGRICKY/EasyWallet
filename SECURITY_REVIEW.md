# EasyWallet - revue technique

## Corrections appliquees
- Suppression des identifiants superadmin par defaut. Le bootstrap admin exige maintenant `ADMIN_USER` et `ADMIN_PASSWORD` explicites.
- Durcissement production: `DEBUG=False`, HTTPS redirect, cookies Secure, HSTS, `X_FRAME_OPTIONS=DENY`, `nosniff`.
- `ALLOWED_HOSTS` devient configurable par variable d'environnement.
- Le code secret transactionnel n'est plus affiche dans le profil ni dans Django Admin.
- Les nouveaux codes secrets sont hashes avec le mecanisme de hash Django.
- Compatibilite avec les anciens codes en clair: au premier controle valide, ils sont automatiquement convertis en hash.
- Backend email de production remplace par SMTP configurable, sans dependance fantome `anymail`.

## Points importants restant a planifier
1. Remplacer progressivement les `FloatField` monetaires par `DecimalField` (migration de donnees a preparer avec prudence).
2. Ajouter des tests de concurrence pour depot/retrait/transfert et verrouiller toutes les mutations de solde avec `transaction.atomic()` + `select_for_update()`.
3. Ajouter rate limiting / verrouillage temporaire apres plusieurs mauvais codes secrets et tentatives de connexion.
4. Ajouter journal d'audit immuable pour les operations financieres et changements de roles/permissions.
5. Deplacer les medias KYC (piece d'identite) vers un stockage prive avec URLs signees; ne pas les servir comme medias publics en production.
6. Ajouter CI: tests, `manage.py check --deploy`, lint/format, analyse de dependances.
7. Retirer du depot `.venv/`, `venv/`, `db.sqlite3` et `.git/` lors des livrables/deploiements.

## Validation effectuee ici
- Compilation Python de tout le projet: OK.
- `manage.py check` / tests Django non executes dans cet environnement car les dependances ne sont pas installees et l'acces reseau de `pip` est indisponible.

## Fonctions ajoutées — 23 août 2026

- **Biométrie pour tous les utilisateurs** via WebAuthn (empreinte, Face ID/Touch ID compatible, Android biometrics, Windows Hello selon appareil/navigateur). EasyWallet ne stocke jamais l'empreinte ou le visage : uniquement la clé publique WebAuthn.
- **Webcam client** à la création et à la modification : capture directe via `getUserMedia`, conversion sécurisée côté serveur et limite de 5 Mo.
- **Impression transaction / imprimante livret** : vue compacte A6 (105 × 148 mm), bouton Imprimer, compatible avec le dialogue d'impression système. Les réglages de marge/offset finaux dépendent du modèle exact d'imprimante livret.
- **Droits de signature client** : plusieurs signataires par compte, spécimen de signature, CIN/NIF, droits dépôt/retrait/transfert, signature conjointe et limite de transaction.

### Déploiement

1. `pip install -r requirements.txt`
2. `python manage.py migrate`
3. En production, définir `WEBAUTHN_RP_ID` au domaine exact, par exemple `wallet.example.com`.
4. La biométrie et la webcam nécessitent HTTPS en production.
5. Tester/calibrer le format d'impression avec le modèle réel d'imprimante livret avant mise en service.

## Calibration livret v5
- Calibration par operateur/poste: largeur/hauteur papier, offsets haut/gauche, marges, hauteur de ligne, nombre de lignes/page et taille de police.
- Feuille test imprimable avant utilisation du vrai livret.
- Continuation automatique: le nombre de lignes deja imprimees determine la prochaine ligne libre; les nouvelles ecritures commencent a cet emplacement.
- Pagination automatique: si les nouvelles ecritures depassent la page courante, elles sont reparties sur les pages suivantes dans l'ordre chronologique.
- Entete optionnelle pour les livrets pre-imprimes.
- La calibration finale doit etre faite avec le modele physique exact de l'imprimante et du livret.
