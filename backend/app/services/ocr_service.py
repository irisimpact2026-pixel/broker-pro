"""
Service OCR 100 % LOCAL — OpenCV + Tesseract. Aucun appel réseau, aucun LLM.

Pipeline pour chaque image :
  1. Normalisation géométrique : détection des 4 coins de la carte →
     correction de perspective → mise à l'endroit → deskew → upscale ~1600 px
  2. OCR Tesseract multi-variantes (gris/CLAHE, Otsu, adaptatif) avec
     sélection de la meilleure hypothèse par score de confiance
  3. Parsing structurel ancré sur dictionnaires (noms, villes, métiers,
     marques) puis sur la position des lignes, enfin sur des regex
  4. Translittération arabe → latin (dictionnaire tunisien + table de
     caractères en convention française)

IMPORTANT — les données extraites sont des SUGGESTIONS.
Rien n'est écrit dans le profil client tant qu'un humain n'a pas confirmé via
PUT /api/v1/pieces-jointes/{id}/ocr. Chaque champ est accompagné d'un score
de confiance dans "_confiance", et les champs douteux sont listés dans
"_a_verifier" pour que l'interface les mette en évidence.
"""
import re
import hashlib
import asyncio
import unicodedata
from collections import OrderedDict
from datetime import datetime
from typing import Optional, Tuple, List, Dict, Any


# ─── Seuils ───────────────────────────────────────────────────────────────────

CONF_CHAMP_MIN = 55.0    # sous ce score un champ est marqué "à vérifier"
CONF_STOP = 80.0         # au-dessus on arrête d'essayer d'autres variantes
CONF_DICO = 95.0         # score attribué à une valeur trouvée en dictionnaire
TESS_TIMEOUT = 25        # secondes max par appel Tesseract
LARGEUR_CIBLE = 1600     # px — Tesseract vise ~300 DPI


# ─── Normalisation arabe ──────────────────────────────────────────────────────

_HARAKAT = re.compile(
    r"[ؐ-ًؚ-ٰٟـۖ-ۭ]"
)
_CHIFFRES_AR = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _norm_chiffres(texte: str) -> str:
    """Convertit les chiffres arabo-indiens en chiffres latins."""
    return texte.translate(_CHIFFRES_AR)


def _ar_norm(texte: str) -> str:
    """Normalise l'arabe pour la recherche : harakat, tatweel, alef, ya."""
    if not texte:
        return ""
    texte = unicodedata.normalize("NFKC", texte)
    texte = _HARAKAT.sub("", texte)
    for src in "آأإٱ":       # آ أ إ ٱ → ا
        texte = texte.replace(src, "ا")
    texte = texte.replace("ى", "ي")     # ى → ي
    texte = re.sub(r"[^\w\s؀-ۿ/\-.]", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()


def _est_arabe(texte: str) -> bool:
    """True si la majorité des lettres de la chaîne sont arabes."""
    lettres = [c for c in texte if c.isalpha()]
    if not lettres:
        return False
    arabes = [c for c in lettres if "؀" <= c <= "ۿ"]
    return len(arabes) >= len(lettres) * 0.6


def _sans_article(mot: str) -> str:
    """Retire l'article défini ال en tête de mot."""
    return mot[2:] if len(mot) > 4 and mot.startswith("ال") else mot


# ─── Dictionnaires de translittération (convention française tunisienne) ──────
# La translittération n'a pas de règle déterministe : قايس s'écrit GAIES et non
# QYS. Le dictionnaire couvre les formes fréquentes, la table de caractères
# sert de repli pour le reste.

_NOMS_RAW = {
    "بن علي": "BEN ALI", "الطرابلسي": "TRABELSI", "بن صالح": "BEN SALAH",
    "الشريف": "CHERIF", "قايس": "GAIES", "قابس": "GAIES", "الجبالي": "JEBALI",
    "بلحاج": "BELHAJ", "بوعزيزي": "BOUAZIZI", "الحمروني": "HAMROUNI",
    "المبروك": "MABROUK", "السلامي": "SLAMI", "الغربي": "GHARBI",
    "العايدي": "AIDI", "الزواري": "ZOUARI", "المثلوثي": "MATHLOUTHI",
    "الرياحي": "RIAHI", "العبيدي": "ABIDI", "بن عمر": "BEN OMAR",
    "الشابي": "CHEBBI", "الفرشيشي": "FERCHICHI", "الهمامي": "HAMMAMI",
    "بن يوسف": "BEN YOUSSEF", "الساحلي": "SAHLI", "النفزي": "NEFZI",
    "الجويني": "JOUINI", "الكافي": "KEFI", "المنصوري": "MANSOURI",
    "البجاوي": "BEJAOUI", "السويسي": "SOUISSI", "العلوي": "ALOUI",
    "الجلاصي": "JLASSI", "الدريدي": "DRIDI", "الرحماني": "RAHMANI",
    "المؤدب": "MOUEDDEB", "الشعباني": "CHAABANI", "الحاجي": "HAJJI",
    "العرفاوي": "ARFAOUI", "البوغانمي": "BOUGHANMI", "الطويل": "TOUIL",
    "الشتيوي": "CHTIOUI", "الحداد": "HADDAD", "النجار": "NAJJAR",
    "بن عيسى": "BEN AISSA", "الغزواني": "GHAZOUANI", "المهيري": "MHIRI",
    "المستيري": "MESTIRI", "بن محمد": "BEN MOHAMED", "بن عمار": "BEN AMMAR",
    "العماري": "AMMARI", "الخليفي": "KHELIFI", "بن حسن": "BEN HASSEN",
    "الورتاني": "OUERTANI", "العياري": "AYARI", "الزيتوني": "ZITOUNI",
    "المرزوقي": "MARZOUKI", "السبعي": "SEBAI", "الماجري": "MAJRI",
    "الغديري": "GHDIRI", "الشاوش": "CHAOUACH", "الفقيه": "FEKIH",
    "بوعلي": "BOUALI", "بوسعيد": "BOUSAID", "الطيبي": "TAIBI",
    "الرزقي": "REZGUI", "الفهري": "FEHRI", "الباجي": "BAJI",
    "بن رمضان": "BEN RAMDHAN", "الهاني": "HANI", "القروي": "GARROUI",
    "المصمودي": "MASMOUDI", "البوزيدي": "BOUZIDI", "الكشو": "KECHOU",
    "بلقاسم": "BELKACEM", "الشيخ": "CHIKH", "عبد الله": "ABDALLAH",
}

# prénom arabe → (translittération, sexe)
_PRENOMS_RAW = {
    "محمد": ("MOHAMED", "M"), "أحمد": ("AHMED", "M"), "علي": ("ALI", "M"),
    "كريم": ("KARIM", "M"), "أمين": ("AMINE", "M"), "يوسف": ("YOUSSEF", "M"),
    "حاتم": ("HATEM", "M"), "سامي": ("SAMI", "M"), "وليد": ("WALID", "M"),
    "معز": ("MOEZ", "M"), "نبيل": ("NABIL", "M"), "رياض": ("RIADH", "M"),
    "منير": ("MOUNIR", "M"), "صابر": ("SABER", "M"), "طارق": ("TAREK", "M"),
    "أنيس": ("ANIS", "M"), "مهدي": ("MEHDI", "M"), "سفيان": ("SOFIENE", "M"),
    "بلال": ("BILEL", "M"), "أيمن": ("AYMEN", "M"), "حسن": ("HASSEN", "M"),
    "حسام": ("HOUSSEM", "M"), "نادر": ("NADER", "M"), "فراس": ("FIRAS", "M"),
    "زياد": ("ZIED", "M"), "مروان": ("MARWEN", "M"), "ياسين": ("YASSINE", "M"),
    "عماد": ("IMED", "M"), "خالد": ("KHALED", "M"), "رضا": ("RIDHA", "M"),
    "صلاح": ("SALAH", "M"), "إبراهيم": ("IBRAHIM", "M"), "عمر": ("OMAR", "M"),
    "بشير": ("BECHIR", "M"), "الهادي": ("HEDI", "M"), "المنجي": ("MONGI", "M"),
    "الطيب": ("TAYEB", "M"), "عادل": ("ADEL", "M"), "فتحي": ("FETHI", "M"),
    "جمال": ("JAMEL", "M"), "كمال": ("KAMEL", "M"), "شكري": ("CHOKRI", "M"),
    "لطفي": ("LOTFI", "M"), "مختار": ("MOKHTAR", "M"), "حمادي": ("HAMADI", "M"),
    "عزيز": ("AZIZ", "M"), "أسامة": ("OUSSAMA", "M"), "إسكندر": ("SKANDER", "M"),
    "غازي": ("GHAZI", "M"), "حكيم": ("HAKIM", "M"), "جلال": ("JALEL", "M"),
    "مالك": ("MALEK", "M"), "رامي": ("RAMI", "M"), "سيف": ("SEIF", "M"),
    "أكرم": ("AKRAM", "M"), "نزار": ("NIZAR", "M"), "وسيم": ("WASSIM", "M"),
    "هيثم": ("HAYTHEM", "M"), "إلياس": ("ILYES", "M"), "أيوب": ("AYOUB", "M"),
    "عصام": ("ISSAM", "M"), "منذر": ("MONDHER", "M"), "توفيق": ("TAOUFIK", "M"),
    "مصطفى": ("MUSTAPHA", "M"), "نور الدين": ("NOUREDDINE", "M"),
    "عبد الرحمان": ("ABDERRAHMEN", "M"), "عبد العزيز": ("ABDELAZIZ", "M"),
    "فاطمة": ("FATMA", "F"), "عائشة": ("AICHA", "F"), "مريم": ("MARIEM", "F"),
    "سارة": ("SARRA", "F"), "أمل": ("AMEL", "F"), "سلمى": ("SALMA", "F"),
    "نجاة": ("NAJET", "F"), "ليلى": ("LEILA", "F"), "سنية": ("SONIA", "F"),
    "حنان": ("HANEN", "F"), "إيمان": ("IMEN", "F"), "رانية": ("RANIA", "F"),
    "أسماء": ("ASMA", "F"), "هدى": ("HOUDA", "F"), "نور": ("NOUR", "F"),
    "ياسمين": ("YASMINE", "F"), "رحمة": ("RAHMA", "F"), "خديجة": ("KHADIJA", "F"),
    "زينب": ("ZEINEB", "F"), "صابرين": ("SABRINE", "F"), "أميرة": ("AMIRA", "F"),
    "وفاء": ("WAFA", "F"), "سميرة": ("SAMIRA", "F"), "نادية": ("NADIA", "F"),
    "منى": ("MONA", "F"), "دليلة": ("DALILA", "F"), "راضية": ("RADHIA", "F"),
    "فتحية": ("FATHIA", "F"), "جميلة": ("JAMILA", "F"), "نعيمة": ("NAIMA", "F"),
    "ألفة": ("OLFA", "F"), "سعيدة": ("SAIDA", "F"), "منية": ("MONIA", "F"),
    "بسمة": ("BASMA", "F"), "شيراز": ("CHIRAZ", "F"), "إنصاف": ("INSAF", "F"),
    "سيرين": ("SIRINE", "F"), "أروى": ("ARWA", "F"), "هالة": ("HELA", "F"),
    "دنيا": ("DORRA", "F"), "كوثر": ("KAOUTHAR", "F"), "نسرين": ("NESRINE", "F"),
}

_VILLES_RAW = {
    "تونس": "TUNIS", "صفاقس": "SFAX", "سوسة": "SOUSSE", "القيروان": "KAIROUAN",
    "بنزرت": "BIZERTE", "قابس": "GABES", "أريانة": "ARIANA", "قفصة": "GAFSA",
    "المنستير": "MONASTIR", "نابل": "NABEUL", "بن عروس": "BEN AROUS",
    "مدنين": "MEDENINE", "باجة": "BEJA", "جندوبة": "JENDOUBA",
    "المهدية": "MAHDIA", "سليانة": "SILIANA", "الكاف": "LE KEF",
    "توزر": "TOZEUR", "قبلي": "KEBILI", "سيدي بوزيد": "SIDI BOUZID",
    "تطاوين": "TATAOUINE", "زغوان": "ZAGHOUAN", "منوبة": "MANOUBA",
    "القصرين": "KASSERINE", "جرجيس": "ZARZIS", "جربة": "DJERBA",
    "حمام سوسة": "HAMMAM SOUSSE", "المرسى": "LA MARSA", "قرطاج": "CARTHAGE",
    "رادس": "RADES", "حلق الوادي": "LA GOULETTE", "الحمامات": "HAMMAMET",
    "المروج": "EL MOUROUJ", "الزهراء": "EZZAHRA", "حمام الأنف": "HAMMAM LIF",
    "المنيهلة": "MNIHLA", "التضامن": "ETTADHAMEN", "سكرة": "SOUKRA",
    "قرمبالية": "GROMBALIA", "منزل تميم": "MENZEL TEMIME", "قليبية": "KELIBIA",
    "مساكن": "MSAKEN", "قصر هلال": "KSAR HELLAL", "المكنين": "MOKNINE",
    "جمال": "JEMMAL", "قصور الساف": "KSOUR ESSEF", "الشابة": "CHEBBA",
    "دوز": "DOUZ", "متلوي": "METLAOUI", "الرديف": "REDEYEF",
    "بني خيار": "BENI KHIAR", "أجيم": "AJIM", "بنقردان": "BEN GARDANE",
}

_METIERS_RAW = {
    "طالب": "Étudiant", "طالبة": "Étudiante", "مهندس": "Ingénieur",
    "موظف": "Employé", "موظفة": "Employée", "تاجر": "Commerçant",
    "بدون مهنة": "Sans emploi", "طبيب": "Médecin", "أستاذ": "Professeur",
    "معلم": "Instituteur", "محاسب": "Comptable", "تقني": "Technicien",
    "عامل": "Ouvrier", "فلاح": "Agriculteur", "سائق": "Chauffeur",
    "ممرض": "Infirmier", "ممرضة": "Infirmière", "محامي": "Avocat",
    "صحفي": "Journaliste", "متقاعد": "Retraité", "ربة بيت": "Femme au foyer",
    "حلاق": "Coiffeur", "نجار": "Menuisier", "حداد": "Forgeron",
    "خباز": "Boulanger", "بناء": "Maçon", "كهربائي": "Électricien",
    "ميكانيكي": "Mécanicien", "صيدلي": "Pharmacien", "معماري": "Architecte",
    "جندي": "Militaire", "شرطي": "Policier", "خياط": "Tailleur",
    "طاهي": "Cuisinier", "بحار": "Marin", "صياد": "Pêcheur",
    "مندوب": "Représentant", "سكرتير": "Secrétaire", "مدير": "Directeur",
    "عسكري": "Militaire", "رسام": "Peintre", "مبرمج": "Développeur",
}

_MOIS_RAW = {
    # calendrier tunisien
    "جانفي": 1, "فيفري": 2, "مارس": 3, "أفريل": 4, "ماي": 5, "جوان": 6,
    "جويلية": 7, "أوت": 8, "سبتمبر": 9, "أكتوبر": 10, "نوفمبر": 11,
    "ديسمبر": 12,
    # variantes standard arabes
    "يناير": 1, "فبراير": 2, "أبريل": 3 + 1, "مايو": 5, "يونيو": 6,
    "يوليو": 7, "أغسطس": 8, "شتنبر": 9, "اكتوبر": 10, "نونبر": 11,
}

# table de caractères — repli quand le mot est absent des dictionnaires
_TRANSLIT_CHAR = {
    "ا": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh",
    "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "ch", "ص": "s",
    "ض": "dh", "ط": "t", "ظ": "dh", "ع": "a", "غ": "gh", "ف": "f", "ق": "k",
    "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "ou", "ي": "i",
    "ة": "a", "ء": "", "ئ": "i", "ؤ": "ou", "پ": "p", "ڤ": "g", "ڨ": "g",
    "چ": "tch", "ژ": "j", "ٓ": "",
}

# dictionnaires normalisés (clés passées par _ar_norm)
NOMS = {_ar_norm(k): v for k, v in _NOMS_RAW.items()}
PRENOMS = {_ar_norm(k): v for k, v in _PRENOMS_RAW.items()}
VILLES = {_ar_norm(k): v for k, v in _VILLES_RAW.items()}
METIERS = {_ar_norm(k): v for k, v in _METIERS_RAW.items()}
MOIS_AR = {_ar_norm(k): v for k, v in _MOIS_RAW.items()}

# mots-clés à ignorer sur une CIN (en-têtes et libellés de champs)
_CIN_BRUIT = {_ar_norm(m) for m in [
    "الجمهورية التونسية", "الجمهورية", "التونسية", "وزارة الداخلية", "وزارة",
    "الداخلية", "بطاقة تعريف وطنية", "بطاقة", "تعريف", "وطنية", "اللقب",
    "الاسم", "تاريخ الولادة", "تاريخ", "الولادة", "مكانها", "المهنة",
    "العنوان", "الأم", "الأب", "رقم", "سلمت", "بتاريخ", "التوقيع",
]}

_LABELS_VERSO = {_ar_norm(m) for m in [
    "المهنة", "العنوان", "الأم", "أم", "سلمت", "بتاريخ", "التوقيع",
    "صاحب البطاقة", "الوالدة",
]}


def _lookup(dico: Dict[str, Any], mot: str):
    """Recherche tolérante : forme normalisée, sans article, variantes ة/ه."""
    cle = _ar_norm(mot)
    for candidat in (
        cle,
        _sans_article(cle),
        cle.replace("ة", "ه"),
        cle.replace("ه", "ة"),
        _sans_article(cle).replace("ة", "ه"),
    ):
        if candidat in dico:
            return dico[candidat]
    return None


def _translit_mot(mot: str) -> str:
    """Translittère un mot arabe en latin (dictionnaires puis table de caractères)."""
    for dico in (NOMS, PRENOMS, VILLES):
        trouve = _lookup(dico, mot)
        if trouve:
            return trouve[0] if isinstance(trouve, tuple) else trouve
    cle = _ar_norm(mot)
    if cle in ("بن", "بنت", "ولد"):
        return "BEN"
    if cle.startswith("ال") and len(cle) > 4:      # article défini
        cle = cle[2:]
    sortie = "".join(_TRANSLIT_CHAR.get(c, c if c.isascii() else "") for c in cle)
    sortie = re.sub(r"(.)\1{2,}", r"\1\1", sortie)           # anti-bégaiement OCR
    return sortie.upper()


def _translit(texte: str) -> str:
    """Translittère une chaîne arabe complète."""
    if not texte:
        return ""
    if not _est_arabe(texte):
        return re.sub(r"\s+", " ", texte).strip()
    mots = [m for m in _ar_norm(texte).split() if m]
    return " ".join(_translit_mot(m) for m in mots if _translit_mot(m)).strip()


# ─── Tesseract ────────────────────────────────────────────────────────────────

class OcrIndisponible(RuntimeError):
    """Tesseract absent ou non fonctionnel sur la machine."""


def _pytesseract():
    try:
        import pytesseract
    except ImportError as exc:
        raise OcrIndisponible(
            "pytesseract n'est pas installé (pip install pytesseract)"
        ) from exc

    from app.core.config import settings
    chemin = (getattr(settings, "TESSERACT_CMD", "") or "").strip()
    if chemin:
        pytesseract.pytesseract.tesseract_cmd = chemin
    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:
        raise OcrIndisponible(
            "Binaire Tesseract introuvable — installez tesseract-ocr "
            "(paquets fra + ara) ou renseignez TESSERACT_CMD dans .env"
        ) from exc
    return pytesseract


def _langues_disponibles() -> set:
    try:
        return set(_pytesseract().get_languages(config=""))
    except Exception:
        return set()


def _langue(souhaitee: str) -> str:
    """Filtre une chaîne 'ara+fra' selon les packs réellement installés."""
    dispo = _langues_disponibles()
    if not dispo:
        return souhaitee
    gardees = [code for code in souhaitee.split("+") if code in dispo]
    return "+".join(gardees) if gardees else "eng"


# ─── Normalisation géométrique (OpenCV) ───────────────────────────────────────

def _cv():
    try:
        import cv2
        import numpy as np
        return cv2, np
    except ImportError as exc:
        raise OcrIndisponible("opencv-python-headless / numpy manquant") from exc


def _decode(image_bytes: bytes):
    cv2, np = _cv()
    img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Image illisible ou format non supporté")
    return img


def _ordonner_quad(pts):
    """Ordonne 4 points en (haut-gauche, haut-droit, bas-droit, bas-gauche)."""
    _, np = _cv()
    rect = np.zeros((4, 2), dtype="float32")
    somme = pts.sum(axis=1)
    diff = np.diff(pts, axis=1).ravel()
    rect[0] = pts[int(np.argmin(somme))]
    rect[2] = pts[int(np.argmax(somme))]
    rect[1] = pts[int(np.argmin(diff))]
    rect[3] = pts[int(np.argmax(diff))]
    return rect


def _trouver_carte(img):
    """Détecte le plus grand quadrilatère convexe : le contour de la carte."""
    cv2, np = _cv()
    h, w = img.shape[:2]
    echelle = 900.0 / max(h, w)
    petit = cv2.resize(img, None, fx=echelle, fy=echelle) if echelle < 1 else img
    gris = cv2.cvtColor(petit, cv2.COLOR_BGR2GRAY)
    gris = cv2.GaussianBlur(gris, (5, 5), 0)
    bords = cv2.Canny(gris, 50, 150)
    bords = cv2.dilate(bords, np.ones((3, 3), np.uint8), iterations=2)
    contours, _ = cv2.findContours(bords, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    aire_totale = petit.shape[0] * petit.shape[1]
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        if (len(approx) == 4
                and cv2.isContourConvex(approx)
                and cv2.contourArea(approx) > 0.25 * aire_totale
                and cv2.contourArea(approx) < 0.99 * aire_totale):
            quad = approx.reshape(4, 2).astype("float32")
            return quad / echelle if echelle < 1 else quad
    return None


def _redresser_perspective(img, quad):
    cv2, np = _cv()
    rect = _ordonner_quad(quad)
    tl, tr, br, bl = rect
    largeur = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    hauteur = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if largeur < 200 or hauteur < 120:
        return img
    dst = np.array(
        [[0, 0], [largeur - 1, 0], [largeur - 1, hauteur - 1], [0, hauteur - 1]],
        dtype="float32",
    )
    matrice = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(img, matrice, (largeur, hauteur))


def _deskew(img):
    """Corrige une inclinaison résiduelle de moins de 15°."""
    cv2, np = _cv()
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    seuil = cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(seuil > 0))
    if len(coords) < 100:
        return img
    angle = cv2.minAreaRect(coords.astype("float32"))[-1]
    angle = -(90 + angle) if angle < -45 else -angle
    if not 0.3 < abs(angle) < 15:
        return img
    h, w = img.shape[:2]
    matrice = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(
        img, matrice, (w, h),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE,
    )


def _upscale(img, largeur_cible: int = LARGEUR_CIBLE):
    cv2, _ = _cv()
    h, w = img.shape[:2]
    if w >= largeur_cible:
        return img
    facteur = largeur_cible / float(w)
    return cv2.resize(img, (largeur_cible, int(h * facteur)), interpolation=cv2.INTER_CUBIC)


def _preparer(image_bytes: bytes, paysage: bool = False):
    """Décodage → recadrage carte → orientation → deskew → upscale."""
    cv2, _ = _cv()
    img = _decode(image_bytes)
    quad = _trouver_carte(img)
    if quad is not None:
        img = _redresser_perspective(img, quad)
    if paysage and img.shape[0] > img.shape[1]:
        img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    img = _deskew(img)
    return _upscale(img)


def _variantes(img):
    """Génère les prétraitements par ordre de rendement décroissant."""
    cv2, np = _cv()
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gris)
    yield "clahe", cv2.bilateralFilter(clahe, 7, 50, 50)

    debruite = cv2.medianBlur(gris, 3)
    yield "otsu", cv2.threshold(
        debruite, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )[1]

    yield "adaptatif", cv2.adaptiveThreshold(
        debruite, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10
    )


# ─── Extraction des lignes OCR ────────────────────────────────────────────────

def _lignes_tesseract(img, langue: str, psm: int = 6) -> Tuple[List[dict], float]:
    """Retourne les lignes détectées (texte, confiance, position) + confiance globale."""
    pt = _pytesseract()
    config = f"--oem 1 --psm {psm}"
    data = pt.image_to_data(
        img, lang=langue, config=config,
        output_type=pt.Output.DICT, timeout=TESS_TIMEOUT,
    )

    groupes: Dict[tuple, dict] = {}
    for i in range(len(data["text"])):
        mot = (data["text"][i] or "").strip()
        conf = float(data["conf"][i])
        if not mot or conf < 0:
            continue
        cle = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        g = groupes.setdefault(cle, {
            "mots": [], "confs": [],
            "top": data["top"][i], "bottom": 0,
            "left": data["left"][i], "right": 0, "hauteur": 0,
        })
        g["mots"].append(mot)
        g["confs"].append(conf)
        g["top"] = min(g["top"], data["top"][i])
        g["bottom"] = max(g["bottom"], data["top"][i] + data["height"][i])
        g["left"] = min(g["left"], data["left"][i])
        g["right"] = max(g["right"], data["left"][i] + data["width"][i])
        g["hauteur"] = max(g["hauteur"], data["height"][i])

    lignes = [{
        "texte": " ".join(g["mots"]),
        "conf": sum(g["confs"]) / len(g["confs"]),
        "top": g["top"], "bottom": g["bottom"],
        "left": g["left"], "right": g["right"], "hauteur": g["hauteur"],
    } for g in groupes.values()]
    lignes.sort(key=lambda l: (l["top"], l["left"]))

    total_car = sum(len(l["texte"]) for l in lignes)
    conf_globale = (
        sum(l["conf"] * len(l["texte"]) for l in lignes) / total_car
        if total_car else 0.0
    )
    return lignes, conf_globale


_CACHE: "OrderedDict[str, Tuple[List[dict], float]]" = OrderedDict()
_CACHE_MAX = 24


def _cle_cache(image_bytes: bytes, langue: str, psm: int, paysage: bool) -> str:
    return f"{hashlib.sha1(image_bytes).hexdigest()}:{langue}:{psm}:{paysage}"


def _ocr_sync(
    image_bytes: bytes, langue: str, psm: int = 6, paysage: bool = False
) -> Tuple[List[dict], float]:
    """OCR multi-variantes avec sélection de la meilleure hypothèse. Bloquant."""
    langue = _langue(langue)
    cle = _cle_cache(image_bytes, langue, psm, paysage)
    if cle in _CACHE:
        _CACHE.move_to_end(cle)
        return _CACHE[cle]

    img = _preparer(image_bytes, paysage=paysage)
    meilleur: Tuple[List[dict], float] = ([], -1.0)
    for _nom, variante in _variantes(img):
        try:
            lignes, conf = _lignes_tesseract(variante, langue, psm)
        except OcrIndisponible:
            raise
        except Exception:
            continue
        if conf > meilleur[1]:
            meilleur = (lignes, conf)
        if conf >= CONF_STOP:
            break

    if meilleur[1] < 0:
        meilleur = ([], 0.0)

    _CACHE[cle] = meilleur
    if len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    return meilleur


async def _ocr(
    image_bytes: bytes, langue: str = "ara+fra", psm: int = 6, paysage: bool = False
) -> Tuple[List[dict], float]:
    return await asyncio.to_thread(_ocr_sync, image_bytes, langue, psm, paysage)


def _texte_complet(lignes: List[dict]) -> str:
    return "\n".join(l["texte"] for l in lignes)


# ─── Utilitaires de parsing ───────────────────────────────────────────────────

_RE_DATE = re.compile(r"\b(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4})\b")
_RE_DATE_AR = re.compile(r"\b(\d{1,2})\s+([^\s\d]+)\s+(\d{4})\b")
_RE_CIN = re.compile(r"\b(\d{8})\b")


def _date_fr(jour: str, mois: str, annee: str) -> Optional[str]:
    try:
        j, m, a = int(jour), int(mois), int(annee)
    except (TypeError, ValueError):
        return None
    if not (1 <= j <= 31 and 1 <= m <= 12 and 1900 <= a <= 2100):
        return None
    return f"{j:02d}/{m:02d}/{a:04d}"


def _chercher_date(texte: str) -> Optional[str]:
    """Trouve une date au format latin ou avec un mois arabe."""
    texte = _norm_chiffres(texte)
    m = _RE_DATE.search(texte)
    if m:
        date = _date_fr(*m.groups())
        if date:
            return date
    m = _RE_DATE_AR.search(texte)
    if m:
        mois = _lookup(MOIS_AR, m.group(2))
        if mois:
            return _date_fr(m.group(1), str(mois), m.group(3))
    return None


def _contient_mois_ar(texte: str) -> bool:
    mots = _ar_norm(texte).split()
    return any(_lookup(MOIS_AR, mot) for mot in mots)


def _est_bruit(texte: str, bruit: set) -> bool:
    cle = _ar_norm(texte)
    if not cle:
        return True
    if cle in bruit:
        return True
    mots = cle.split()
    if not mots:
        return True
    # ligne composée uniquement de libellés
    return all(m in bruit or _sans_article(m) in bruit for m in mots)


def _nettoyer_libelles(texte: str, labels: set) -> str:
    """Retire les mots-libellés d'une ligne pour ne garder que la valeur."""
    mots = [m for m in _ar_norm(texte).split()
            if m not in labels and _sans_article(m) not in labels]
    return " ".join(mots)


def _fusionner(base: dict, complement: dict, confs: dict, conf_valeur: float) -> dict:
    """Complète base avec complement pour les clés absentes ou nulles."""
    for cle, valeur in complement.items():
        if valeur not in (None, "", []) and base.get(cle) in (None, "", []):
            base[cle] = valeur
            confs.setdefault(cle, conf_valeur)
    return base


def _finaliser(result: dict, confs: dict, lignes: List[dict], conf_globale: float) -> dict:
    """Nettoie le résultat et y joint les métadonnées de confiance."""
    propre = {
        k: v for k, v in result.items()
        if not k.startswith("_") and v not in (None, "", [])
    }
    meta = {k: v for k, v in result.items() if k.startswith("_")}

    propre["_confiance"] = {
        k: round(confs.get(k, conf_globale)) for k in propre
    }
    propre["_a_verifier"] = sorted(
        k for k in propre
        if not k.startswith("_") and confs.get(k, conf_globale) < CONF_CHAMP_MIN
    )
    propre["_conf_globale"] = round(conf_globale)
    propre["_ocr_moteur"] = "tesseract-local"
    if lignes:
        propre["_texte_brut"] = _texte_complet(lignes)[:2000]
    propre.update(meta)
    return propre


# ─── CIN : recto ──────────────────────────────────────────────────────────────

def _parse_cin_recto(lignes: List[dict]) -> Tuple[dict, dict]:
    """
    Parse le recto d'une CIN tunisienne.

    Structure de la carte (6 lignes de données) :
      1 numéro CIN (8 chiffres)  2 nom (اللقب)  3 prénom (الاسم)
      4 filiation père/grand-père (« بن … بن … ») → IGNORÉE
      5 date de naissance        6 lieu de naissance
    L'identification est d'abord faite par dictionnaire (prénom, ville), puis
    par position, ce qui reste correct même si une ligne est mal segmentée.
    """
    result: dict = {}
    confs: dict = {}

    # ── numéro CIN : 8 chiffres, on privilégie la ligne aux plus gros glyphes
    candidats = []
    for ligne in lignes:
        for m in _RE_CIN.finditer(_norm_chiffres(ligne["texte"])):
            candidats.append((ligne["hauteur"], ligne["conf"], m.group(1)))
    if candidats:
        candidats.sort(key=lambda c: (c[0], c[1]), reverse=True)
        result["cin_numero"] = candidats[0][2]
        confs["cin_numero"] = candidats[0][1]

    # ── date de naissance : ligne contenant un mois arabe ou une date latine
    for ligne in lignes:
        if _contient_mois_ar(ligne["texte"]) or _RE_DATE.search(_norm_chiffres(ligne["texte"])):
            date = _chercher_date(ligne["texte"])
            if date:
                result["date_naissance"] = date
                confs["date_naissance"] = ligne["conf"]
                break

    # ── lignes de contenu arabe (hors en-têtes et libellés)
    contenu = [
        l for l in lignes
        if _est_arabe(l["texte"])
        and not _est_bruit(l["texte"], _CIN_BRUIT)
        and not _contient_mois_ar(l["texte"])
        and len(_ar_norm(l["texte"])) >= 3
    ]

    # ── ancrage dictionnaire : ville de naissance
    reste = []
    for ligne in contenu:
        ville = None
        mots = _ar_norm(ligne["texte"]).split()
        for taille in (3, 2, 1):                     # « سيدي بوزيد » avant « سيدي »
            for i in range(len(mots) - taille + 1):
                ville = _lookup(VILLES, " ".join(mots[i:i + taille]))
                if ville:
                    break
            if ville:
                break
        if ville and "lieu_naissance" not in result:
            result["lieu_naissance"] = ville
            confs["lieu_naissance"] = CONF_DICO
        else:
            reste.append(ligne)

    # ── ancrage dictionnaire : prénom (donne aussi le sexe)
    encore = []
    for ligne in reste:
        trouve = None
        for mot in _ar_norm(ligne["texte"]).split():
            trouve = _lookup(PRENOMS, mot)
            if trouve:
                break
        if trouve and "prenom" not in result:
            result["prenom"] = trouve[0]
            confs["prenom"] = CONF_DICO
            result["sexe"] = trouve[1]
            confs["sexe"] = 70.0        # déduit du prénom, non lu sur la carte
        else:
            encore.append(ligne)

    # ── filiation : ligne avec « بن » répété ou 3+ mots → à écarter
    filiation = _ar_norm("بن")
    utiles = [
        l for l in encore
        if not (_ar_norm(l["texte"]).split().count(filiation) >= 2
                or len(_ar_norm(l["texte"]).split()) >= 4)
    ]

    # ── repli positionnel pour nom / prénom
    if "nom" not in result and utiles:
        result["nom"] = _translit(utiles[0]["texte"]).upper()
        confs["nom"] = utiles[0]["conf"]
        utiles = utiles[1:]
    if "prenom" not in result and utiles:
        result["prenom"] = _translit(utiles[0]["texte"]).capitalize()
        confs["prenom"] = utiles[0]["conf"]

    return result, confs


# ─── CIN : verso ──────────────────────────────────────────────────────────────

def _parse_cin_verso(lignes: List[dict]) -> Tuple[dict, dict]:
    """Verso : métier (المهنة), adresse (2 lignes), date de délivrance."""
    result: dict = {}
    confs: dict = {}

    for ligne in lignes:
        date = _chercher_date(ligne["texte"])
        if date:
            result["date_delivrance"] = date
            confs["date_delivrance"] = ligne["conf"]
            break

    contenu = [
        l for l in lignes
        if _est_arabe(l["texte"]) and len(_ar_norm(l["texte"])) >= 3
        and not _chercher_date(l["texte"])
    ]

    # métier par dictionnaire
    adresse_lignes = []
    for ligne in contenu:
        valeur = _nettoyer_libelles(ligne["texte"], _LABELS_VERSO)
        if not valeur:
            continue
        metier = None
        mots = valeur.split()
        for taille in (2, 1):
            for i in range(len(mots) - taille + 1):
                metier = _lookup(METIERS, " ".join(mots[i:i + taille]))
                if metier:
                    break
            if metier:
                break
        if metier and "metier" not in result:
            result["metier"] = metier
            confs["metier"] = CONF_DICO
        else:
            adresse_lignes.append((valeur, ligne["conf"]))

    if adresse_lignes:
        # la première ligne du verso est le nom de la mère → écartée si 1re position
        morceaux = adresse_lignes[1:] if len(adresse_lignes) > 2 else adresse_lignes
        textes = [_translit(t) for t, _ in morceaux[:2] if _translit(t)]
        if textes:
            result["adresse"] = ", ".join(textes)
            confs["adresse"] = sum(c for _, c in morceaux[:2]) / len(morceaux[:2])

    return result, confs


# ─── CIN : repli regex sur texte brut ─────────────────────────────────────────

def _cin_depuis_texte(texte: str) -> dict:
    """Dernier recours : regex sur le texte OCR brut."""
    result = {}
    texte = _norm_chiffres(texte)
    m = _RE_CIN.search(texte)
    if m:
        result["cin_numero"] = m.group(1)
    date = _chercher_date(texte)
    if date:
        result["date_naissance"] = date
    for mot in _ar_norm(texte).split():
        if "lieu_naissance" not in result:
            ville = _lookup(VILLES, mot)
            if ville:
                result["lieu_naissance"] = ville
    majuscules = [
        l.strip() for l in texte.split("\n")
        if l.strip().isupper() and len(l.strip()) > 2 and l.strip().isalpha()
    ]
    if len(majuscules) >= 2:
        result.setdefault("nom", majuscules[0])
        result.setdefault("prenom", majuscules[1])
    return result


# ─── Carte grise ──────────────────────────────────────────────────────────────

_REGIONS = ["TU", "RS", "GR", "MR", "NT", "SB", "SF", "SL", "SM", "SN",
            "SS", "ST", "SZ"]

_MARQUES = [
    "PEUGEOT", "RENAULT", "VOLKSWAGEN", "TOYOTA", "HYUNDAI", "KIA", "FORD",
    "FIAT", "SEAT", "DACIA", "CITROEN", "CITROËN", "MERCEDES", "BMW", "AUDI",
    "SUZUKI", "NISSAN", "MITSUBISHI", "MAZDA", "HONDA", "SKODA", "OPEL",
    "CHEVROLET", "ISUZU", "MAHINDRA", "CHERY", "GEELY", "MG", "VOLVO",
    "LAND ROVER", "JEEP", "MINI", "SSANGYONG", "IVECO", "DFSK", "WALLYS",
]

_CARBURANTS = [
    (("DIESEL", "GAZOLE", "GASOIL", "مازوت"), "Diesel"),
    (("ESSENCE", "SANS PLOMB", "بنزين"), "Essence"),
    (("HYBRIDE", "HYBRID"), "Hybride"),
    (("ELECTRIQUE", "ÉLECTRIQUE", "ELECTRIC"), "Electrique"),
    (("GPL", "LPG"), "GPL"),
]

_CODES_CG = {
    "immatriculation": ("A",),
    "date_mise_circulation": ("B",),
    "proprietaire": ("C.1", "C1"),
    "adresse_proprietaire": ("C.4", "C4", "C.3", "C3"),
    "marque_vehicule": ("D.1", "D1"),
    "modele_vehicule": ("D.3", "D3", "D.2", "D2"),
    "vin": ("E",),
    "carburant": ("P.3", "P3"),
    "puissance_fiscale": ("Q",),
}


def _valeur_apres_code(lignes: List[dict], codes: Tuple[str, ...]) -> Tuple[Optional[str], float]:
    """Cherche « (D.1) VALEUR » et retourne la partie droite de la ligne."""
    for ligne in lignes:
        texte = ligne["texte"]
        for code in codes:
            motif = re.compile(
                r"\(?\s*" + re.escape(code).replace(r"\.", r"\s*[.,]?\s*") + r"\s*\)?[\s:.\-]+(.+)",
                re.IGNORECASE,
            )
            m = motif.search(texte)
            if m:
                valeur = m.group(1).strip(" :.-–")
                if len(valeur) >= 2:
                    return valeur, ligne["conf"]
    return None, 0.0


def _parse_carte_grise(lignes: List[dict]) -> Tuple[dict, dict]:
    """Extraction par codes de champ européens, puis par regex sur le texte."""
    result: dict = {}
    confs: dict = {}
    texte = _norm_chiffres(_texte_complet(lignes))
    texte_maj = texte.upper()

    # ── 1. ancrage sur les codes de champ
    for champ, codes in _CODES_CG.items():
        valeur, conf = _valeur_apres_code(lignes, codes)
        if not valeur:
            continue
        if champ == "puissance_fiscale":
            m = re.search(r"(\d{1,2})", _norm_chiffres(valeur))
            if m:
                result[champ] = int(m.group(1))
                confs[champ] = conf
        elif champ in ("date_mise_circulation",):
            date = _chercher_date(valeur)
            if date:
                result[champ] = date
                confs[champ] = conf
        elif champ == "vin":
            m = re.search(r"([A-HJ-NPR-Z0-9]{17})", valeur.upper().replace(" ", ""))
            if m:
                result[champ] = m.group(1)
                confs[champ] = conf
        else:
            result[champ] = valeur.upper() if champ in (
                "immatriculation", "proprietaire", "marque_vehicule", "modele_vehicule"
            ) else valeur
            confs[champ] = conf

    # ── 2. immatriculation par motif (latin ou arabe)
    if not result.get("immatriculation"):
        m = re.search(
            r"\b(\d{1,4})\s*(" + "|".join(_REGIONS) + r")\s*(\d{1,5})\b",
            texte_maj,
        )
        if m:
            result["immatriculation"] = f"{m.group(1)}{m.group(2)}{m.group(3)}"
            confs["immatriculation"] = 70.0
        else:
            m = re.search(r"(\d{1,4})\s*تونس\s*(\d{1,5})", texte)
            if m:
                result["immatriculation"] = f"{m.group(1)}TU{m.group(2)}"
                confs["immatriculation"] = 65.0

    # ── 3. marque / modèle par dictionnaire
    if not result.get("marque_vehicule"):
        for marque in _MARQUES:
            if marque in texte_maj:
                result["marque_vehicule"] = marque.replace("CITROEN", "CITROËN").title()
                confs["marque_vehicule"] = CONF_DICO
                break

    # ── 4. carburant
    if not result.get("carburant"):
        for motifs, valeur in _CARBURANTS:
            if any(mot in texte_maj or mot in texte for mot in motifs):
                result["carburant"] = valeur
                confs["carburant"] = 85.0
                break

    # ── 5. puissance fiscale
    if not result.get("puissance_fiscale"):
        m = re.search(r"\b(\d{1,2})\s*(?:CV|CH)\b", texte_maj)
        if m:
            result["puissance_fiscale"] = int(m.group(1))
            confs["puissance_fiscale"] = 75.0

    # ── 6. VIN
    if not result.get("vin"):
        m = re.search(r"\b([A-HJ-NPR-Z0-9]{17})\b", texte_maj)
        if m:
            result["vin"] = m.group(1)
            confs["vin"] = 70.0

    # ── 7. dates et année
    if not result.get("date_mise_circulation"):
        date = _chercher_date(texte)
        if date:
            result["date_mise_circulation"] = date
            confs["date_mise_circulation"] = 60.0

    if not result.get("annee_vehicule"):
        if result.get("date_mise_circulation"):
            result["annee_vehicule"] = int(result["date_mise_circulation"][-4:])
            confs["annee_vehicule"] = confs.get("date_mise_circulation", 60.0)
        else:
            m = re.search(r"\b(19[7-9]\d|20[0-3]\d)\b", texte)
            if m:
                result["annee_vehicule"] = int(m.group(1))
                confs["annee_vehicule"] = 55.0

    # ── 8. propriétaire : ligne en majuscules de 2-4 mots si non trouvé
    if not result.get("proprietaire"):
        for ligne in lignes:
            mots = ligne["texte"].split()
            if (2 <= len(mots) <= 4
                    and all(m.isalpha() and m.isupper() and len(m) > 2 for m in mots)
                    and not any(mq in ligne["texte"].upper() for mq in _MARQUES)):
                result["proprietaire"] = ligne["texte"].strip()
                confs["proprietaire"] = ligne["conf"]
                break

    return result, confs


# ─── Permis de conduire ───────────────────────────────────────────────────────

_CATEGORIES = ["A1", "A+", "A", "B+E", "BE", "B", "C+E", "CE", "C", "D1", "D", "H"]


def _parse_permis(lignes: List[dict]) -> Tuple[dict, dict]:
    result: dict = {}
    confs: dict = {}
    texte = _norm_chiffres(_texte_complet(lignes))
    texte_maj = texte.upper()

    # numéro de permis : suit « N° » / « رقم », sinon plus long bloc alphanum
    m = re.search(r"(?:N[°ºO]|NUM(?:ERO)?|رقم)\s*[:.\-]?\s*([A-Z0-9/\-]{5,20})",
                  texte_maj)
    if m:
        result["numero_permis"] = m.group(1).strip("/-")
        confs["numero_permis"] = 75.0
    else:
        m = re.search(r"\b(\d{6,12})\b", texte)
        if m:
            result["numero_permis"] = m.group(1)
            confs["numero_permis"] = 55.0

    # dates : la plus ancienne = naissance, la suivante = délivrance
    dates = []
    for ligne in lignes:
        date = _chercher_date(ligne["texte"])
        if date:
            dates.append((date, ligne["conf"]))
    vues = []
    for date, conf in dates:
        if date not in [d for d, _ in vues]:
            vues.append((date, conf))
    if vues:
        triees = sorted(vues, key=lambda d: d[0][-4:])
        result["date_naissance"] = triees[0][0]
        confs["date_naissance"] = triees[0][1]
        if len(triees) > 1:
            result["date_delivrance"] = triees[1][0]
            confs["date_delivrance"] = triees[1][1]
        if len(triees) > 2:
            result["date_expiration"] = triees[-1][0]
            confs["date_expiration"] = triees[-1][1]

    # nom / prénom : dictionnaire puis lignes en majuscules
    for ligne in lignes:
        for mot in _ar_norm(ligne["texte"]).split():
            trouve = _lookup(PRENOMS, mot)
            if trouve and "prenom" not in result:
                result["prenom"] = trouve[0].capitalize()
                confs["prenom"] = CONF_DICO
        nom_dico = _lookup(NOMS, ligne["texte"])
        if nom_dico and "nom" not in result:
            result["nom"] = nom_dico
            confs["nom"] = CONF_DICO
    if "nom" not in result or "prenom" not in result:
        majuscules = [
            l for l in lignes
            if l["texte"].replace(" ", "").isalpha() and l["texte"].isupper()
            and 2 < len(l["texte"]) < 30
        ]
        if majuscules and "nom" not in result:
            result["nom"] = majuscules[0]["texte"].strip()
            confs["nom"] = majuscules[0]["conf"]
            majuscules = majuscules[1:]
        if majuscules and "prenom" not in result:
            result["prenom"] = majuscules[0]["texte"].strip().capitalize()
            confs["prenom"] = majuscules[0]["conf"]

    # catégories
    trouvees = []
    zone = texte_maj
    m = re.search(r"(?:CAT[EÉ]GORIES?|صنف|أصناف)(.{0,120})", texte_maj, re.DOTALL)
    if m:
        zone = m.group(1)
    for cat in _CATEGORIES:
        if re.search(r"(?<![A-Z0-9])" + re.escape(cat) + r"(?![A-Z0-9])", zone):
            if not any(cat != c and cat in c for c in trouvees):
                trouvees.append(cat)
    if trouvees:
        result["categories"] = trouvees
        confs["categories"] = 65.0

    # lieu de délivrance par dictionnaire de villes
    for ligne in lignes:
        mots = _ar_norm(ligne["texte"]).split()
        for taille in (3, 2, 1):
            for i in range(len(mots) - taille + 1):
                ville = _lookup(VILLES, " ".join(mots[i:i + taille]))
                if ville and "lieu_delivrance" not in result:
                    result["lieu_delivrance"] = ville
                    confs["lieu_delivrance"] = CONF_DICO
    if "lieu_delivrance" not in result:
        for latin in set(VILLES.values()):
            if latin in texte_maj:
                result["lieu_delivrance"] = latin
                confs["lieu_delivrance"] = 80.0
                break

    return result, confs


# ─── API publique : extraction ────────────────────────────────────────────────

async def extract_cin_data(
    image_bytes: bytes, verso_bytes: Optional[bytes] = None
) -> dict:
    """
    Extrait les données d'une CIN tunisienne, 100 % en local.
    Les valeurs retournées sont des suggestions à confirmer par un humain.
    """
    result: dict = {}
    confs: dict = {}
    lignes: List[dict] = []
    conf_globale = 0.0

    try:
        lignes, conf_globale = await _ocr(image_bytes, "ara+fra", psm=6, paysage=True)
        recto, conf_recto = _parse_cin_recto(lignes)
        result.update(recto)
        confs.update(conf_recto)

        # repli regex si les champs critiques manquent
        if not result.get("cin_numero") or not result.get("nom"):
            lignes_alt, conf_alt = await _ocr(image_bytes, "ara+fra", psm=4, paysage=True)
            recto_alt, conf_recto_alt = _parse_cin_recto(lignes_alt)
            result = _fusionner(result, recto_alt, confs, conf_alt)
            result = _fusionner(
                result, _cin_depuis_texte(_texte_complet(lignes_alt)), confs, conf_alt
            )
            if conf_alt > conf_globale:
                lignes, conf_globale = lignes_alt, conf_alt

    except OcrIndisponible as exc:
        result["_ocr_error"] = str(exc)
        return _finaliser(result, confs, lignes, conf_globale)
    except Exception as exc:
        result["_ocr_error"] = f"OCR recto: {exc}"

    if verso_bytes:
        try:
            lignes_v, conf_v = await _ocr(verso_bytes, "ara+fra", psm=6, paysage=True)
            verso, conf_verso = _parse_cin_verso(lignes_v)
            result = _fusionner(result, verso, confs, conf_v)
            confs.update({k: v for k, v in conf_verso.items() if k in result})
        except Exception:
            pass

    return _finaliser(result, confs, lignes, conf_globale)


async def extract_carte_grise_data(
    image_bytes: bytes, verso_bytes: Optional[bytes] = None
) -> dict:
    """Extrait les données d'une carte grise tunisienne, 100 % en local."""
    result: dict = {}
    confs: dict = {}
    lignes: List[dict] = []
    conf_globale = 0.0

    try:
        lignes, conf_globale = await _ocr(image_bytes, "fra+ara", psm=6)
        principal, conf_principal = _parse_carte_grise(lignes)
        result.update(principal)
        confs.update(conf_principal)

        if not result.get("immatriculation") or not result.get("marque_vehicule"):
            lignes_alt, conf_alt = await _ocr(image_bytes, "fra+ara", psm=4)
            alt, conf_alt_champs = _parse_carte_grise(lignes_alt)
            result = _fusionner(result, alt, confs, conf_alt)
            confs.update({k: v for k, v in conf_alt_champs.items() if k in result})
            if conf_alt > conf_globale:
                lignes, conf_globale = lignes_alt, conf_alt

    except OcrIndisponible as exc:
        result["_ocr_error"] = str(exc)
        return _finaliser(result, confs, lignes, conf_globale)
    except Exception as exc:
        result["_ocr_error"] = f"OCR recto: {exc}"

    if verso_bytes:
        try:
            lignes_v, conf_v = await _ocr(verso_bytes, "fra+ara", psm=6)
            verso, conf_verso = _parse_carte_grise(lignes_v)
            result = _fusionner(result, verso, confs, conf_v)
            confs.update({k: v for k, v in conf_verso.items() if k in result})
        except Exception:
            pass

    return _finaliser(result, confs, lignes, conf_globale)


async def extract_permis_data(
    image_bytes: bytes, verso_bytes: Optional[bytes] = None
) -> dict:
    """Extrait les données d'un permis de conduire, 100 % en local."""
    result: dict = {}
    confs: dict = {}
    lignes: List[dict] = []
    conf_globale = 0.0

    try:
        lignes, conf_globale = await _ocr(image_bytes, "fra+ara", psm=6)
        principal, conf_principal = _parse_permis(lignes)
        result.update(principal)
        confs.update(conf_principal)
    except OcrIndisponible as exc:
        result["_ocr_error"] = str(exc)
        return _finaliser(result, confs, lignes, conf_globale)
    except Exception as exc:
        result["_ocr_error"] = f"OCR recto: {exc}"

    if verso_bytes:
        try:
            lignes_v, conf_v = await _ocr(verso_bytes, "fra+ara", psm=6)
            verso, conf_verso = _parse_permis(lignes_v)
            result = _fusionner(result, verso, confs, conf_v)
            confs.update({k: v for k, v in conf_verso.items() if k in result})
        except Exception:
            pass

    # ancienneté du permis
    if result.get("date_delivrance") and not result.get("annees_permis"):
        try:
            delivrance = datetime.strptime(result["date_delivrance"], "%d/%m/%Y")
            annees = datetime.utcnow().year - delivrance.year
            if 0 <= annees <= 70:
                result["annees_permis"] = annees
                confs["annees_permis"] = confs.get("date_delivrance", conf_globale)
        except ValueError:
            pass

    return _finaliser(result, confs, lignes, conf_globale)


# ─── Classification locale de document ────────────────────────────────────────

_CLASSIFY_LABELS = {
    "cin":         "Carte d'Identité Nationale (CIN)",
    "carte_grise": "Carte Grise",
    "permis":      "Permis de conduire",
    "vignette":    "Vignette",
    "constat":     "Constat amiable",
    "facture":     "Facture",
}

# (motif, poids) — les motifs arabes et latins sont testés sur le texte OCR
_INDICES = {
    "cin": [
        ("بطاقة تعريف وطنية", 5), ("تعريف وطنية", 4), ("الجمهورية التونسية", 2),
        ("اللقب", 3), ("الاسم", 2), ("تاريخ الولادة", 3), ("مكانها", 3),
        ("CARTE D'IDENTITE", 4), ("IDENTITE NATIONALE", 4),
    ],
    "carte_grise": [
        ("CARTE GRISE", 5), ("IMMATRICULATION", 4), ("CERTIFICAT", 3),
        ("MISE EN CIRCULATION", 4), ("PUISSANCE", 2), ("CHASSIS", 3),
        ("رخصة السياقة في الطرقات", 3), ("بطاقة رمادية", 5),
        ("VEHICULE", 2), ("GENRE", 1), ("CARROSSERIE", 3),
    ],
    "permis": [
        ("PERMIS DE CONDUIRE", 5), ("PERMIS", 3), ("رخصة سياقة", 5),
        ("CATEGORIE", 2), ("CATÉGORIE", 2), ("DRIVING LICEN", 4),
        ("أصناف", 2),
    ],
    "vignette": [
        ("VIGNETTE", 5), ("TAXE DE CIRCULATION", 4), ("معلوم الجولان", 4),
        ("الأداء على وسائل النقل", 4),
    ],
    "constat": [
        ("CONSTAT AMIABLE", 5), ("CONSTAT", 3), ("CROQUIS", 3),
        ("VEHICULE A", 3), ("VEHICULE B", 3), ("ASSURE", 1),
        ("تصريح بالحادث", 4), ("CIRCONSTANCES", 3),
    ],
    "facture": [
        ("FACTURE", 5), ("TOTAL", 2), ("MONTANT", 2), ("T.V.A", 3),
        ("TVA", 2), ("HORS TAXE", 3), ("TTC", 2), ("فاتورة", 5),
        ("REGLEMENT", 2),
    ],
}


def _score_document(texte: str, ratio: float) -> Dict[str, float]:
    """Score chaque type par mots-clés, ajusté par le format de l'image."""
    texte_maj = texte.upper()
    texte_ar = _ar_norm(texte)
    scores: Dict[str, float] = {}
    for type_doc, indices in _INDICES.items():
        score = 0.0
        for motif, poids in indices:
            cible = texte_ar if _est_arabe(motif) else texte_maj
            aiguille = _ar_norm(motif) if _est_arabe(motif) else motif
            if aiguille and aiguille in cible:
                score += poids
        scores[type_doc] = score

    # une CIN et un permis sont au format carte bancaire (ratio ~1.58)
    if 1.35 <= ratio <= 1.80:
        scores["cin"] += 1.5
        scores["permis"] += 1.0
    # constat et facture sont des A4 (ratio ~0.7 en portrait)
    if ratio < 0.85:
        scores["constat"] += 1.0
        scores["facture"] += 1.0
        scores["cin"] -= 1.0
    return scores


SEUIL_SCORE_MIN = 4.0    # score minimal pour affirmer un type
SEUIL_ECART_MIN = 1.5    # écart minimal avec le second pour éviter les faux positifs


def decider_type_document(scores: Dict[str, float]) -> str:
    """Décide le type de document à partir des scores par type.

    Isolé de classify_document pour être évaluable sans image : l'évaluation du
    classifieur (eval/runners/run_doc_type.py) appelle exactement cette fonction,
    et non une réimplémentation de la règle de décision.
    """
    if not scores:
        return "autre"
    meilleur = max(scores, key=lambda k: scores[k])
    # il faut au moins un mot-clé fort, sinon on n'affirme rien
    if scores[meilleur] < SEUIL_SCORE_MIN:
        return "autre"
    # et un écart net avec le deuxième
    ordonnes = sorted(scores.values(), reverse=True)
    second = ordonnes[1] if len(ordonnes) > 1 else 0.0
    if scores[meilleur] - second < SEUIL_ECART_MIN:
        return "autre"
    return meilleur


async def classify_document(image_bytes: bytes) -> str:
    """
    Identifie le type de document localement : 'cin', 'carte_grise', 'permis',
    'vignette', 'constat', 'facture', ou 'autre' si le score est trop faible.
    """
    try:
        lignes, _conf = await _ocr(image_bytes, "fra+ara", psm=6)
        texte = _texte_complet(lignes)
        if not texte.strip():
            return "autre"

        def _ratio() -> float:
            img = _preparer(image_bytes)
            h, w = img.shape[:2]
            return w / float(h) if h else 1.0

        ratio = await asyncio.to_thread(_ratio)
        return decider_type_document(_score_document(texte, ratio))
    except Exception:
        return "autre"


async def ocr_disponible() -> Tuple[bool, str]:
    """Diagnostic pour /health : Tesseract est-il opérationnel ?"""
    def _check() -> Tuple[bool, str]:
        try:
            pt = _pytesseract()
            version = str(pt.get_tesseract_version()).split()[0]
            langues = sorted(_langues_disponibles() & {"fra", "ara", "eng"})
            return True, f"tesseract {version} (langues: {', '.join(langues) or 'aucune'})"
        except OcrIndisponible as exc:
            return False, str(exc)
        except Exception as exc:
            return False, str(exc)

    return await asyncio.to_thread(_check)
