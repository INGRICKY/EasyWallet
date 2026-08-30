# HTTPS, caméra et biométrie — EasyWallet

La caméra (`getUserMedia`) et WebAuthn/biométrie nécessitent un **contexte sécurisé**. `localhost`/`127.0.0.1` sont généralement acceptés pour le développement, mais un téléphone, une tablette ou un PC distant doit ouvrir EasyWallet en **HTTPS**.

## Production
1. Associer un domaine au service EasyWallet.
2. Activer un certificat TLS/SSL chez l'hébergeur ou le reverse proxy.
3. Copier les variables de `.env.production.example` et remplacer `easywallet.example.com` par le vrai domaine.
4. `WEBAUTHN_RP_ID` doit être le nom de domaine, sans `https://`, sans chemin et normalement sans port.
5. Redémarrer l'application.
6. Tester `https://votre-domaine/...` depuis téléphone et ordinateur.

Django force HTTPS en production, utilise les cookies Secure, HSTS et `X-Forwarded-Proto` pour fonctionner correctement derrière un proxy HTTPS.

## Réseau local
Ne pas utiliser `http://192.168.x.x:8000` pour la caméra/biométrie sur un autre appareil. Utiliser un domaine HTTPS valide ou un reverse proxy local avec certificat approuvé par les appareils.

## Vérification navigateur
Dans la console JavaScript :

```js
window.isSecureContext
```

doit retourner `true`. Pour la caméra, `navigator.mediaDevices` doit exister. Pour WebAuthn, `window.PublicKeyCredential` doit exister.
