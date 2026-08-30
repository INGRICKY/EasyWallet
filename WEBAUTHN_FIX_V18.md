# EasyWallet V18 — Correctif WebAuthn

Correctif de l'erreur Firefox : `options.publicKey is undefined`.

## Changements
- Réponse serveur WebAuthn stabilisée sous la forme `{ok: true, options: {publicKey: ...}}`.
- Compatibilité avec `publicKey`, `public_key` et les sérialisations snake_case/camelCase.
- Validation explicite de `challenge`, `user.id` et `pubKeyCredParams` avant appel au navigateur.
- Conversion Base64URL -> ArrayBuffer faite uniquement après validation.
- Messages d'erreur plus précis côté navigateur.
- Même correctif appliqué à : inscription client, dossier client/admin, paramètres biométriques utilisateur.
- Clé publique COSE stockée correctement en CBOR (et non via `bytes(dict)`).

## Prérequis
- `pip install -r requirements.txt`
- HTTPS en production (localhost reste autorisé pour développement).
- `WEBAUTHN_RP_ID` doit correspondre exactement au domaine utilisé, sans protocole ni port.
