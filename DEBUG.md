# RAPPORT DE DEBUG - PROXY SOSPLAY IPTV

## Architecture
- **Techno** : Python Flask + Gunicorn + Docker
- **Port** : 5055 (interne 5000)
- **Point d'entrée** : `http://localhost:5055/playlist.m3u`

## Mécanisme d'Extraction (Pipeline)
1. **Listing** : Scraping de `sosplay.net/livetv-sport-france-streaming-gratuit` pour obtenir les URLs `/regardertv-xxx`.
2. **Parsing ID** : Scraping de chaque page chaîne pour extraire le vrai ID Hoca (`data-embed="/part/Ll.php?id=2/XX"`).
3. **JS Unpacking** : Le player `hoca6.com` utilise une fonction JS `source: XXX()` qui assemble l'URL finale via un tableau de caractères. Le script `app.py` simule cet assemblage.
4. **URL Signée** : L'URL obtenue contient des jetons `md5` et `expires` dynamiques liés à la session.

## Erreurs rencontrées & Solutions

1. **Blocage 302 (Redirection)** : Le proxy faisait un redirect vers l'URL signée. **ÉCHEC** : Jellyfin/FFmpeg perd le `Referer` lors de la redirection → HTML en retour.
2. **Blocage Cookies/Session** : Les serveurs de flux vérifient le fingerprint. `cloudscraper` a échoué, seul `curl` avec des headers précis passe pour le scraping initial.
3. **Referer incorrect sur segments** : Le proxy passait l'URL m3u8 comme Referer → 403. Fix : forcer `Referer: https://hoca6.com/`.
4. **Solution actuelle (Tunneling)** :
   - Route `/stream.m3u8` : Télécharge le vrai M3U8, remplace les URLs des segments par des liens locaux `/segment.ts?url=BASE64`.
   - Route `/segment.ts` : Relaye les octets binaires via `requests` streaming en injectant le bon `Referer`.

## Fichiers clés
- `app.py` : Logique complète de scraping, tunneling et extraction.
- `docker-compose.yml` : Déploiement Docker avec résolution DNS intégrée.
