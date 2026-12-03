#!/usr/bin/env bash
# Branche des clés manquantes dans le .env du profil unique, saisies par le
# professionnel dans son terminal : les valeurs ne transitent jamais par le
# chat. Copier ce gabarit dans ~/.narragora/brancher-cles-<nom-enquete>.sh,
# garder PROFILE sur narragora, régler la liste KEY_SPECS, puis chmod 700.
# L'identifiant ZOTERO_GROUP_ID ne se branche pas ici, il vit dans le .env du
# Bibliotheque/RAG/ de l'enquête, une bibliothèque de groupe par enquête.
# KEY_SPECS : une entrée par ligne, format <clé>|<masquée|visible>|<libellé>
# — masquée pour un secret (read -rs), visible pour un identifiant.

set -euo pipefail

PROFILE="narragora"
ENV_FILE="$HOME/.hermes/profiles/${PROFILE}/.env"

KEY_SPECS='BRAVE_SEARCH_API_KEY|masquee|Clé API Brave Search
MINERU_API_KEY|masquee|Clé API MinerU'

if [ ! -f "$ENV_FILE" ]; then
    echo "Erreur : $ENV_FILE introuvable." >&2
    exit 1
fi

upsert() {
    # upsert <clé> <valeur> — remplace la ligne existante ou ajoute à la fin.
    local key="$1" value="$2" tmp
    tmp=$(mktemp)
    if grep -qE "^${key}=" "$ENV_FILE"; then
        awk -v k="$key" -v v="$value" 'index($0, k "=") == 1 { $0 = k "=" v } { print }' \
            "$ENV_FILE" > "$tmp"
    else
        cp "$ENV_FILE" "$tmp"
        printf '%s=%s\n' "$key" "$value" >> "$tmp"
    fi
    cat "$tmp" > "$ENV_FILE"   # le fichier garde son inode et ses droits
    rm -f "$tmp"
}

nouvelle_valeur() {
    # nouvelle_valeur <mode> <libellé> — lit /dev/tty, refuse le vide, renvoie la valeur.
    local mode="$1" label="$2" valeur
    while :; do
        printf '%s : ' "$label"
        if [ "$mode" = masquee ]; then
            read -rsr valeur </dev/tty; printf '\n'
        else
            read -r valeur </dev/tty
        fi
        if [ -n "${valeur// /}" ]; then
            printf '%s' "$valeur"
            return 0
        fi
        echo "Valeur vide, recommence."
    done
}

echo "Branche les clés de l'enquête ${PROFILE} dans :"
echo "  $ENV_FILE"
echo

while IFS='|' read -r key mode label; do
    [ -z "${key// /}" ] && continue
    valeur=$(nouvelle_valeur "$mode" "$label")
    upsert "$key" "$valeur"
done <<< "$KEY_SPECS"

chmod 600 "$ENV_FILE"

echo
echo "Vérification (présence des clés, jamais leurs valeurs) :"
failed=0
while IFS='|' read -r key mode label; do
    [ -z "${key// /}" ] && continue
    if grep -qE "^${key}=." "$ENV_FILE"; then
        echo "  $key : ok"
    else
        echo "  $key : MANQUANT"
        failed=1
    fi
done <<< "$KEY_SPECS"

[ "$failed" -eq 0 ] || exit 1
echo
echo "Terminé. Reviens dans le chat pour la vérification du câblage."
