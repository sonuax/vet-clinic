"""Відмінювання кличок для повідомлень."""

import re

from app.models import Sex

VOWELS = "аеиіоуюяєї"


def genitive(name: str, sex: Sex) -> str | None:
    """Родовий відмінок клички («Барсик» → «Барсика»); None, якщо не вміємо (кілька слів, латиниця)."""
    if not re.fullmatch(r"[А-ЩЬЮЯҐЄІЇа-щьюяґєії'’]{2,}", name) or name.isupper():
        return None
    stem, last = name[:-1], name[-1]
    if last == "а":
        # Луна → Луни, Маша → Маші
        return stem + ("і" if stem[-1].lower() in "жчшщ" else "и")
    if last == "я":
        # Соня → Соні, Мія → Мії
        return stem + ("ї" if stem[-1].lower() in VOWELS + "'’" else "і")
    if last in "еиіуюєї":
        return name  # Чарлі, Джеррі
    if sex == Sex.FEMALE:
        return name  # Ніколь
    if last == "о":
        return stem + "а"  # Сірко → Сірка
    if last in "йь":
        return stem + "я"
    if len(re.findall(f"[{VOWELS}]", name.lower())) > 1:
        if name.endswith("ець"):
            return name[:-3] + "ця"
        if name.endswith("ок"):
            return name[:-2] + "ка"  # Сніжок → Сніжка
    return name + "а"
