"""Licences acceptées dans la bibliothèque publique (liste blanche stricte)."""
from __future__ import annotations

import re

# code -> (libellé, URL canonique, attribution obligatoire ?, partage à l'identique ?)
LICENSES: dict[str, tuple[str, str, bool, bool]] = {
    "CC0-1.0": ("CC0 1.0 (domaine public)", "https://creativecommons.org/publicdomain/zero/1.0/", False, False),
    "PDM-1.0": ("Domaine public (marque PDM)", "https://creativecommons.org/publicdomain/mark/1.0/", False, False),
    "PD-NASA": ("Domaine public (NASA, États-Unis)", "https://www.nasa.gov/nasa-brand-center/images-and-media/", True, False),
    "PD": ("Domaine public", "https://en.wikipedia.org/wiki/Public_domain", False, False),
    "CC-BY-1.0": ("CC BY 1.0", "https://creativecommons.org/licenses/by/1.0/", True, False),
    "CC-BY-2.0": ("CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/", True, False),
    "CC-BY-2.5": ("CC BY 2.5", "https://creativecommons.org/licenses/by/2.5/", True, False),
    "CC-BY-3.0": ("CC BY 3.0", "https://creativecommons.org/licenses/by/3.0/", True, False),
    "CC-BY-4.0": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", True, False),
    "CC-BY-SA-1.0": ("CC BY-SA 1.0", "https://creativecommons.org/licenses/by-sa/1.0/", True, True),
    "CC-BY-SA-2.0": ("CC BY-SA 2.0", "https://creativecommons.org/licenses/by-sa/2.0/", True, True),
    "CC-BY-SA-2.5": ("CC BY-SA 2.5", "https://creativecommons.org/licenses/by-sa/2.5/", True, True),
    "CC-BY-SA-3.0": ("CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/", True, True),
    "CC-BY-SA-4.0": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/", True, True),
}


def label(code: str) -> str:
    return LICENSES.get(code, (code,))[0]


def is_accepted(code: str | None) -> bool:
    return bool(code) and code in LICENSES


def from_url(url: str | None) -> str | None:
    """Déduit un code de licence d'une URL Creative Commons. Renvoie None si inconnue (→ rejet ou quarantaine)."""
    if not url:
        return None
    u = url.lower().replace("http://", "https://")
    if "publicdomain/zero/1.0" in u:
        return "CC0-1.0"
    if "publicdomain/mark/1.0" in u:
        return "PDM-1.0"
    m = re.search(r"creativecommons\.org/licenses/(by|by-sa)/(\d\.\d)", u)
    if m:
        code = f"CC-{m.group(1).upper()}-{m.group(2)}"
        return code if code in LICENSES else None
    return None   # NC, ND, ou inconnu : refusé


def from_wikimedia_short_name(name: str | None) -> str | None:
    """Traduit le LicenseShortName de Commons. Refuse tout ce qui n'est pas dans la liste blanche."""
    if not name:
        return None
    n = name.strip().lower()
    if n in ("cc0", "cc0 1.0", "cc-zero"):
        return "CC0-1.0"
    if n in ("public domain", "pdm", "pd"):
        return "PD"
    m = re.fullmatch(r"cc[ -]by(-sa)?[ -](\d\.\d)", n)
    if m:
        code = f"CC-BY{'-SA' if m.group(1) else ''}-{m.group(2)}"
        return code if code in LICENSES else None
    return None
