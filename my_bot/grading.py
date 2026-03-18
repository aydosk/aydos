from typing import Dict

LEVELS = [
    (70, "A+"),
    (65, "A"),
    (60, "B+"),
    (55, "B"),
    (50, "C+"),
    (46, "C"),
]


def get_grade(score: float) -> str:
    """Перевод баллов в уровень по заданной шкале."""
    for threshold, level in LEVELS:
        if score >= threshold:
            return level
    return "NG"


def score_report(total_score: float, max_score: float) -> Dict[str, str]:
    """Генерация текста и данных для результата ученика."""
    if max_score <= 0:
        pct = 0.0
    else:
        pct = total_score / max_score * 100

    level = get_grade(total_score)
    return {
        "score": f"{total_score:.1f}",
        "percent": f"{pct:.1f}",
        "level": level,
        "message": f"🏆 Балл: {total_score:.1f}, 📈 {pct:.1f}%, 🎓 Бахо: {level}",
    }


def rasch_logit(theta: float, beta: float) -> float:
    """Расчет логита в модели Раша (двоичного теста)."""
    import numpy as np
    return theta - beta


def rasch_prob(theta: float, beta: float) -> float:
    """Вероятность правильного ответа по Рашу."""
    import numpy as np
    return 1.0 / (1.0 + np.exp(-(theta - beta)))
