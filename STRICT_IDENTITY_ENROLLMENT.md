# EasyWallet — Enrôlement d'identité strict

L'ouverture d'un nouveau compte client suit désormais un ordre obligatoire :

1. Scanner **le recto** de la pièce en direct avec la caméra.
2. Scanner **le verso** après validation du recto.
3. Le serveur contrôle la présence des deux scans, leur qualité et l'expiration de la pièce.
4. Si le contrôle KYC n'est pas `VALIDATED`, le compte n'est pas créé.
5. Le dossier est créé **inactif**.
6. L'agent doit enregistrer la biométrie WebAuthn du client.
7. Après succès biométrique, le serveur revérifie le statut KYC, les deux faces et l'expiration puis active le compte.

## Sécurité

- Un simple upload de fichier ne remplace plus le scan direct pendant une nouvelle inscription.
- Une pièce expirée bloque l'inscription.
- Une image de qualité insuffisante bloque l'inscription.
- Aucun bouton « terminer sans empreinte » n'est proposé dans le flux strict.
- L'image brute de l'empreinte n'est jamais stockée. WebAuthn conserve une clé publique.
- Caméra et WebAuthn nécessitent HTTPS hors `localhost`.

## Important

Le contrôle local de l'image et de la date d'expiration ne constitue pas une certification gouvernementale de l'authenticité de la pièce. Une vérification auprès d'une source officielle ou d'un prestataire KYC reste nécessaire si cette garantie est exigée.
