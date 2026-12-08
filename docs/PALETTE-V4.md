# Same Plant : palette v4 « terroir » (VALIDÉE par Dimitri, 8/12 17h40 : « top »)

Remplace la v3. Mêmes rôles de couleurs, en pastel, esprit rustique, authentique, produit du terroir. On GARDE tous les assets (images, icônes, logo).

## Couleurs (aplat / texte ou contour sur fond clair)
| Rôle | Aplat | Texte, contour |
|---|---|---|
| Vert sauge : usines, boutons, liens, couleur principale | #8FB08F | #3F5E45 |
| Terre cuite : RAPPELS SEULEMENT | #C9654C | #8E3B28 |
| Bleu lin : grandes marques (manufacturer brands) | #8FAAC8 | #3E5F84 |
| Ocre abricot : marques de distributeurs (own labels) | #E3AE62 | #8A5A16 (jamais de texte ocre sur fond clair) |
| Gris pierre : pays, produits « to check » | #B3AEA4 | #5F5A52 |

- Fond de page **blanc craie #F7F8F4** (légèrement vert ; JAMAIS crème, beige, kraft ni jaune pâle, règle permanente de Dimitri).
- Encadrés et cartes **#EEF2EA**, bordures **#D8E0D2**, texte principal **#2F3A2F**, texte secondaire #5F6B5F.
- Le bloc Cypher reste le seul bloc sombre : fond **#2F3A2F**, texte #EEF2EA, mots-clés en vert sauge clair #B9D3B4.
- Boutons pleins : fond #3F5E45 (vert sauge foncé) avec texte blanc, ou fond #8FB08F avec texte #2F3A2F. Pas de texte blanc sur un pastel clair (contraste).

## Esprit
- Coins très arrondis (12 à 20 px), ombres très douces.
- Pictos façon tampon ou étiquette d'épicerie : l'ovale de la marque sanitaire comme motif (contour épais, un peu irrégulier ok), étiquettes à coins arrondis, petits filets pointillés.
- Logos des marques dans de **petites bulles rondes** blanches bordées de la couleur de leur rôle (ocre abricot pour un distributeur, bleu lin pour une grande marque).
- Les photos sombres (hero, plant, shelf, cascade) sont des photos encadrées (bord blanc, coins arrondis, ombre douce), jamais en fond de page.

## Typo
- Titres : **Fraunces** version douce (axe SOFT à 100, WONK à 1), graisses 600 à 800.
- Texte et interface : **Nunito Sans** (400, 600, 700). Code : **JetBrains Mono**.
- Google Fonts (vérifié, répond 200) : `https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght,SOFT,WONK@9..144,600..800,100,1&family=Nunito+Sans:wght@400;600;700&family=JetBrains+Mono:wght@400;600&display=swap`
- En CSS : `font-variation-settings: "SOFT" 100, "WONK" 1;` sur les titres.

## Variables (à mettre dans static/theme.css, préfixe --sp-)
--sp-bg #F7F8F4 ; --sp-surface #EEF2EA ; --sp-border #D8E0D2 ; --sp-text #2F3A2F ; --sp-text-2 #5F6B5F ;
--sp-plant #8FB08F ; --sp-plant-ink #3F5E45 ; --sp-recall #C9654C ; --sp-recall-ink #8E3B28 ;
--sp-brand #8FAAC8 ; --sp-brand-ink #3E5F84 ; --sp-own #E3AE62 ; --sp-own-ink #8A5A16 ;
--sp-check #B3AEA4 ; --sp-check-ink #5F5A52 ; --sp-code-bg #2F3A2F ; --sp-code-kw #B9D3B4.

## Aucun tiret cadratin ni demi-cadratin dans les textes.
