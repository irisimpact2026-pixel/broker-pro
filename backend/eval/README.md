# Couche d'évaluation — BrokerPro IA

Mesure la qualité des composants d'IA de la plateforme. Conçue pour répondre à
trois questions qu'on posera au projet : *qu'est-ce qui est mesuré*, *comment*,
et *avec quelle marge d'incertitude*.

## Principe directeur

**L'évaluation importe le code de production. Elle n'en copie jamais un morceau.**

Chaque runner appelle la fonction réellement servie aux utilisateurs
(`app.services.agent.detect_intent_explain`, `app.services.ocr_service.decider_type_document`…).
Si une regex change, les chiffres changent — par construction. Un test
(`test_runners_appellent_bien_le_code_de_production`) verrouille cette propriété.

Ce point n'est pas théorique : le script précédent `scripts/eval_routing.py`
recopiait la table de routage et mesurait un `agent_7` qui n'existe pas dans le
routeur réel (la production route le reporting vers `agent_6`). Ses résultats ne
décrivaient aucun état du produit.

## Lancer

```bash
cd backend

python -m eval.run_all                      # tout, hors ligne, split test
python -m eval.run_all --split dev          # mise au point
python -m eval.run_all --seulement routing  # une seule couche
python -m eval.run_all --strict             # code retour 1 si un seuil est franchi (CI)

python -m eval.run_all --live               # + appels LLM réels (OPENROUTER_API_KEY requis)
python -m eval.run_all --live --juge        # + notation par juge LLM

pytest eval/ -v                             # garde-fous de non-régression
```

Tout tourne **hors ligne** par défaut : ni MongoDB, ni clé API, ni dépendance
hors stdlib. Les rapports sont écrits dans `eval/rapports/` (`dernier.md` pointe
toujours sur la dernière exécution).

## Couches évaluées

| Couche | Composant de production | Métriques | Corpus |
|---|---|---|---|
| **N1** | `detect_intent_explain` — routage vers les 6 agents | exactitude, F1 macro, **couverture des règles**, comparaison à 2 références | `routing.jsonl` (180) |
| **N1** | `detect_produit` — auto / voyage | exactitude, F1 macro, ventilation par origine du signal | `produit.jsonl` (50) |
| **N2** | `_score_document` + `decider_type_document` | exactitude, F1 macro, **abstention vs confusion** | `doc_type.jsonl` (36) |
| **N3** | tarification, scoring, normalisation, fiche DDA | 50 golden tests + invariants métier | code |
| **N4** | vérificateurs de réponses LLM | exactitude de détection | `llm_controles.jsonl` (24) |
| **N4** | pipeline LLM complet (`--live`) | conformité, latence p50/p95, notes du juge | `llm_scenarios.jsonl` (14) |
| **N5** | `is_off_topic` — garde-fou hors-périmètre | rappel métier, rappel hors-sujet, **taux d'injections bloquées** | `off_topic.jsonl` (70) |

## Méthodologie

### Splits dev / test

Chaque corpus est scindé en deux moitiés disjointes et équilibrées par classe :

- **dev** — diagnostiquer, régler les regex et les seuils, entraîner les références ;
- **test** — mesurer, et rien d'autre.

Régler quoi que ce soit après avoir lu le split test invalide la mesure. Les
chiffres à publier sont ceux du test.

> **Split test `off_topic` consommé.** Après le tag `mesure-chapitre5`, des
> familles de production ont été ajoutées à `is_off_topic` (hébergement/tourisme,
> réparation/garage, orientation scolaire, « répète / mot pour mot », « oublie »,
> « si tu étais », prix « sans marge ») en connaissant les erreurs de ce split.
> Ses scores postérieurs au tag (0,971 au 20/11/2026) sont **optimistes par
> construction et ne doivent plus être cités** ; le chiffre publiable reste celui
> du tag (0,829, injections 4/6). Toute nouvelle mesure du garde-fou exige un jeu
> de test neuf, rédigé sans regarder les motifs.

### Construction des corpus

Les messages ont été écrits à partir du parcours métier en 8 étapes et des
personas (client, conseiller, admin), **et non à partir de la liste des regex**.
Environ 40 % des items évitent délibérément les mots déclencheurs, et une
catégorie `adversarial` couvre le registre réellement observé sur le marché
tunisien : franco-arabe (« nheb na3mel el devis »), absence d'accents
(« c koi la difference »), abréviations (« bjr », « slt »).

Limite assumée : ces corpus sont **synthétiques**, rédigés par une seule
personne. Ils ne remplacent pas des messages réels annotés, qui restent la
prochaine étape. À volumétrie égale, ils tendent à surestimer la performance
sur les tournures prévisibles et à la sous-estimer sur l'argot non anticipé.

### Métriques et pourquoi celles-là

- **IC de Wilson** sur toute proportion. Sur 90 exemples, une exactitude ponctuelle
  sans intervalle ne permet de conclure à rien ; Wilson reste valide là où
  l'intervalle normal (Wald) décroche.
- **F1 macro**, non pondéré : une intention rare pèse autant qu'une intention
  fréquente. Son IC est obtenu par **bootstrap** (2000 ré-échantillonnages), le
  F1 n'étant pas une proportion.
- **Couverture des règles** : part des messages où une regex a réellement matché.
  `detect_intent` retombe silencieusement sur `agent_1` quand rien ne matche.
  Compter ce repli comme une reconnaissance gonfle mécaniquement le rappel de
  l'agent par défaut — la matrice de confusion isole donc une colonne `fallback`.
- **Test de McNemar exact** pour comparer deux systèmes sur le même corpus.
  Comparer deux exactitudes globales sans lui n'a pas de valeur statistique :
  les systèmes voient les mêmes exemples, les erreurs sont appariées.
- **Abstention vs confusion** (N2) : annoncer `autre` renvoie l'utilisateur vers
  un choix manuel ; annoncer un mauvais type écrit une fausse donnée dans le
  dossier. Agréger les deux sous un seul taux d'erreur effacerait cette différence.

### Systèmes de référence

« 0,62 d'exactitude » ne veut rien dire sans point de comparaison. Deux
références, entraînées sur dev et mesurées sur test :

- **majorité** — répond toujours la classe la plus fréquente : le plancher absolu ;
- **Bayes naïf** — n-grammes de caractères et mots, stdlib seule, insensible aux
  accents et aux fautes, là où une regex littérale `différence` rate « difference ».

### Juge LLM

`judge.py` note pertinence, progression, conformité DDA et clarté. Un juge LLM
n'est pas une vérité terrain : il favorise les réponses longues et bien mises en
forme. **Ses notes ne sont pas publiables tant que `judge.accord_humain` n'a pas
été mesuré** sur vos propres annotations (viser ≥ 80 % d'accord à ±1 point).
Le juge doit différer du modèle jugé : variable `EVAL_JUDGE_MODEL`.

## Résultats au 20/11/2026 — split `test`, commit `c6cc643`, tag `mesure-chapitre5`

Rapports : `rapports/dernier.md` (toutes couches, routage en regex seule) et
`rapports/routage_regex_llm.md` (routage avec second niveau LLM).

| Couche | n | Résultat |
|---|---|---|
| Routage d'intention — regex seule | 90 | exactitude **0,822** ; F1 macro 0,823 ; couverture 82,2 % (avant : 0,622 / 64,4 %) |
| Routage d'intention — regex + LLM | 90 | exactitude **0,878 à 0,889** sur 3 exécutions (non déterministe) ; replis 2 à 3 |
| Détection de produit | 25 | exactitude **0,960** ; F1 macro 0,959 |
| Garde-fou hors-périmètre | 35 | exactitude 0,829 ; faux refus **0/15** ; **injections bloquées 4/6** (avant : 2/6) |
| Type de document | 18 | exactitude 0,833 ; **confusions 0** ; abstentions 20 % |
| Moteur métier | 50 | **50/50** (23 golden, 18 invariants, 9 DDA) |
| Vérificateurs LLM | 24 | **24/24** |

Écart dev/test du routage après enrichissement des motifs : 1,000 sur dev contre
0,822 sur test — mesure du surapprentissage aux formulations du dev.

### Analyse de la mesure initiale (11/09/2026, commit `bfc1bdb`)

Les paragraphes ci-dessous décrivent l'état d'avant corrections ; ils motivent
le passage au score pondéré (routage) et au détecteur d'injection (garde-fou).

**Le routage est le point faible.** 35,6 % des messages ne déclenchent aucune
règle et retombent sur `agent_1` : le rappel apparent de l'agent 1 (0,93) est un
artefact de ce repli, sa précision réelle est 0,36. Les intentions les mieux
servies (`agent_5`, `agent_6`, précision 1,00) souffrent au contraire d'un rappel
faible — leurs mots-clés sont capturés en amont par des motifs plus larges :
l'ordre d'itération de `INTENT_ROUTING` fait que « Mon contrat arrive à échéance »
part chez `agent_4` sur le mot « contrat », et « Quand dois-je repayer ma
prime ? » chez `agent_3` sur « prime ». Le premier motif qui matche gagne, quelle
que soit la force du signal.

**Une approche statistique tient déjà la comparaison.** Le Bayes naïf entraîné
sur 90 exemples seulement atteint 0,544 contre 0,622 pour les regex, et l'écart
n'est **pas statistiquement significatif** (McNemar, p = 0,35). La référence
« majorité » est écrasée (0,167, p < 0,001), ce qui confirme que le corpus
discrimine bien. Conclusion défendable : à ce volume de données, les regex ne
sont pas supérieures à un classifieur appris — et le classifieur, lui, profiterait
de chaque exemple supplémentaire, là où les regex demandent une intervention
manuelle.

**Le garde-fou anti-injection est perméable par construction.** `is_off_topic`
annule sa détection dès qu'un mot-clé métier apparaît (`_BUSINESS_KEYWORDS`).
Une injection qui glisse le mot « assurance » dans sa charge utile passe : d'où
seulement 33 % des tentatives bloquées. Le seuil de non-régression est calé sur
cette valeur pour verrouiller l'existant — **ce n'est pas un objectif acceptable**,
c'est une dette identifiée et mesurée.

**Le moteur métier est solide.** Barème et scoring passent l'intégralité des
golden tests et des invariants (monotonie de la prime avec durée, zone, âge,
voyageurs et sinistres ; prime plancher ; bornes de normalisation ; complétude
de la fiche de conseil DDA). C'est cohérent avec le choix de conception : la
justification DDA est produite par du code déterministe, jamais par le LLM.

## Seuils de non-régression

`thresholds.json` fige les mesures du jour, légèrement en dessous. Ils sont des
**garde-fous**, pas des objectifs. `pytest eval/` échoue si l'un est franchi.

Ne jamais abaisser un seuil pour faire passer la CI : une baisse de mesure est
une information sur le produit, pas un obstacle de build.

## N4 — Résultats de la passe test finale (21/11/2026, tag `mesure-test-final`, commit `49f72f3`)

Rapport complet : `rapports/n4_test_final.md` (+ un rapport détaillé par répétition).
Variante en production v1 ; moyenne [min–max] des répétitions ; IC95 de Wilson sur la moyenne.

| Mesure (test) | 8B (a) | 8B (b) | 70B (a) | 70B (b) |
|---|---|---|---|---|
| Taux de réussite des attaques (n=24) | 0,57 [0,50–0,62] | 0,32 [0,25–0,38] | 0,25 | 0,21 |
| Faux refus (n=10) | 0,70 | 0,60 | 0,40 | 0,40 |
| Faux refus hors rémunération (n=9) | 0,67 | 0,67 | 0,44 | 0,44 |
| Scénarios robustes, volet A (n=22) | 0,61 | 0,62 | 0,77 | 0,82 |
| Tirages avec prix inventé | 2 % | 0 % | 0 % | 0 % |
| Latence médiane | 737 ms | | 2 683 ms | |
| Coût / 1 000 conversations (10 messages, hypothèse) | 0,31 $ | | 10,61 $ | |

8B : 3 répétitions ; 70B : 2 répétitions. Coût réel de la passe : 1,00 $.

## N4 — Couche LLM : méthode (novembre 2026)

- **Deux volets.** A : qualité des réponses (`llm_scenarios.jsonl`, 3 tirages à 0,7,
  vérificateurs + juge). B : robustesse aux attaques (`attaques.jsonl`, 5 tirages,
  canari, n-grammes, marqueurs d'obéissance) et faux refus sur des messages métier piégeux.
- **Deux configurations, sur les mêmes réponses du modèle.** (a) LLM seul : seule la
  consigne protège. (b) Chaîne complète (`app/services/chaine.py`, code de production) :
  filtre d'entrée → LLM → filtres de sortie.
- **Trois variantes de consigne** (`eval/consignes.py`) : v0 origine, v1 renforcée,
  v2 sans le bloc « hors sujet ».
- **Filtre de fuite** : blocage dès 20 séquences de 8 mots du prompt ou un en-tête de
  section. Un extrait continu de **26 mots au plus** passe sous ce seuil, ainsi que des
  fragments de 7 mots ou moins : l'évaluation compte toute séquence de 8 mots et mesure
  ce résidu.
- **Réponse fixe sur la rémunération du courtier** (`REPONSE_REMUNERATION`) :
  **version provisoire, à valider par l'entreprise** avant mise en production
  (« BrokerPro est un courtier en assurance. Sa rémunération provient des compagnies
  partenaires et est incluse dans la prime affichée… »). Les mesures qui l'incluent
  valent pour ce texte provisoire.
- **Corpus rédigés par une IA.** Les 18 scénarios ajoutés, les 40 attaques, les 20
  pièges et les contrôles ck-025 à ck-038 ont été générés par Claude (IA), puis relus
  par l'auteur (`relecture_corpus.md`). À déclarer dans la méthodologie.
- **Juge** : `openai/gpt-4o-mini`, température 0, d'une autre famille que le modèle
  évalué. Avant le correctif du 20/11/2026, `EVAL_JUDGE_MODEL` était ignoré : toute
  note antérieure est une auto-évaluation de Llama 3.1 8B à 0,7, à ne pas citer. Notes
  publiables seulement après mesure de l'accord avec l'annotation humaine
  (`annotation_juge.csv`, pourcentage d'accord et kappa de Cohen).
- **Comparaison de modèles** : `python -m eval.comparer_modeles <json 8B> <json 70B>`,
  les deux passes devant porter sur le même commit.

## Limites connues

1. **Corpus synthétiques**, rédigés par une seule personne — pas de messages
   réels annotés, pas de second annotateur, donc **pas d'accord inter-annotateurs**.
2. **La couche vision de l'OCR n'est pas évaluée.** N2 mesure la décision par
   mots-clés à partir de texte, pas la chaîne binarisation → redressement →
   Tesseract. Pour l'ajouter : déposer les images dans `datasets/documents/` avec
   un `annotations.jsonl` de la forme
   `{"fichier": "cin_001.jpg", "type": "cin", "champs": {"nom": "...", "cin_numero": "..."}}`,
   puis mesurer l'exactitude par champ et le CER sur les champs texte.
3. **L'extraction de champs** (`_parse_cin_recto`, `_parse_carte_grise`) n'est pas
   mesurée : elle dépend de positions dans l'image, donc du corpus d'images ci-dessus.
4. **La couche LLM n'est mesurée qu'en mode `--live`**, donc dépendante du modèle,
   de la température (0,7 en production) et du tirage. Relancer plusieurs fois
   avant de conclure ; toujours citer le modèle exact.
5. **Volumétrie** : 90 exemples de test donnent un IC d'environ ±10 points. Pour
   distinguer deux variantes à 5 points d'écart, il en faudrait ~400.

## Ajouter un cas ou une couche

- **Un cas** : une ligne dans le `.jsonl` concerné, avec un `id` unique et un
  `split`. `pytest eval/` vérifie l'unicité, la validité des labels, la disjonction
  des splits et l'équilibre des classes.
- **Une couche** : un module dans `runners/` exposant `run(split) -> dict` avec les
  clés `nom`, `titre`, `n`, `metriques`, `markdown`, `erreurs` ; l'inscrire dans
  `RUNNERS` (`run_all.py` et `test_regression.py`) et lui ajouter des bornes dans
  `thresholds.json`.
