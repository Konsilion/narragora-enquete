# Convertir un PDF par l'API MinerU

Gestuel de conversion PDF → Markdown par l'API MinerU (`mineru.net`), porté par la clé `MINERU_API_KEY` du `.env` du profil (retirer d'éventuels guillemets à la lecture).

## La chaîne

1. Demander une URL d'upload : `POST https://mineru.net/api/v4/file-urls/batch` en `Authorization: Bearer`, corps `{"enable_formula": false, "enable_table": false, "language": "fr", "files": [{"name": "<fichier.pdf>", "is_ocr_enable": true, "data_id": "<chemin logique>"}]}`. La réponse porte `batch_id` et `file_urls` (une URL presignée par fichier).
2. Uploader le fichier : `PUT` binaire sur l'URL presignée, **sans** en-tête `Content-Type` — une signature presignée le refuse en 403 (urllib en fabrique un par défaut, `curl -T <fichier> <url>` passe).
3. Suivre la conversion : `GET https://mineru.net/api/v4/extract-results/batch/<batch_id>` environ toutes les 10 s, jusqu'à `state` `done` ou `failed`.
4. Récupérer le résultat : `full_zip_url` → dans le zip, le Markdown complet vit dans `full.md`.

## Les pièges

- Vérifier l'en-tête d'un PDF téléchargé : `%PDF`. Une URL qui renvoie du HTML (page de garde, bannière d'abonnement) n'est pas un PDF — la source passe par le crawl web, pas par MinerU.
- Contrôler le nombre de pages (`pdfinfo`) avant l'envoi : la règle de la vague (validation de l'enquêteur au-delà de 30 pages, limite forte au-delà de 100) s'applique à la conversion, et le plafond technique de MinerU est de 200 pages (`number of pages exceeds limit`).
- Une erreur `failed to read file` ne signifie pas forcément un PDF corrompu : le même fichier peut passer au nouvel essai par l'upload `curl -T`. Retélécharger le PDF, vérifier l'en-tête, retenter une fois avant de conclure.
