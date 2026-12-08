"""Festività nazionali italiane (CCNL lavoro domestico) e Pasqua."""
from datetime import date, timedelta


def pasqua(anno: int) -> date:
    """Domenica di Pasqua (algoritmo gregoriano anonimo)."""
    a = anno % 19
    b, c = divmod(anno, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mese = (h + l - 7 * m + 114) // 31
    giorno = ((h + l - 7 * m + 114) % 31) + 1
    return date(anno, mese, giorno)


def festivita_anno(anno: int, patrono: str = "06-29", nome_patrono: str = "Santo Patrono",
                   festa_4_ottobre: bool = True) -> list[tuple[date, str]]:
    """Elenco (data, nome) ordinato. `patrono` nel formato MM-GG, vuoto per escluderlo."""
    elenco = [
        (date(anno, 1, 1), "Capodanno"),
        (date(anno, 1, 6), "Epifania"),
        (pasqua(anno) + timedelta(days=1), "Lunedì dell'Angelo"),
        (date(anno, 4, 25), "Festa della Liberazione"),
        (date(anno, 5, 1), "Festa del Lavoro"),
        (date(anno, 6, 2), "Festa della Repubblica"),
        (date(anno, 8, 15), "Ferragosto"),
        (date(anno, 11, 1), "Ognissanti"),
        (date(anno, 12, 8), "Immacolata Concezione"),
        (date(anno, 12, 25), "Natale"),
        (date(anno, 12, 26), "Santo Stefano"),
    ]
    if festa_4_ottobre and anno >= 2026:  # L. 151/2025
        elenco.append((date(anno, 10, 4), "San Francesco d'Assisi"))
    if patrono:
        try:
            mm, gg = (int(x) for x in patrono.split("-"))
            d = date(anno, mm, gg)
            if d not in {x[0] for x in elenco}:
                elenco.append((d, nome_patrono or "Santo Patrono"))
        except ValueError:
            pass
    return sorted(elenco)
