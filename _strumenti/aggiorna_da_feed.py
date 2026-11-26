#!/usr/bin/env python3
"""Scarica dal foglio di gestione (tramite l'app web dello script Google)
le associazioni abilitate e le notizie pubblicate, e riscrive i dati del sito.

Uso: FEED_URL=... python3 _strumenti/aggiorna_da_feed.py
Poi: python3 _strumenti/genera.py
"""
import base64, io, json, os, re, sys, unicodedata, urllib.request
from datetime import date
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
DATI = RADICE / "_dati"
FOTO = RADICE / "img" / "notizie"
FEED = os.environ.get("FEED_URL", "").strip()
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]
PAROLE_VUOTE = {"di", "del", "della", "dei", "delle", "e", "la", "il", "lo", "le", "per", "in", "a", "da", "the", "of",
                "associazione", "asd", "aps", "odv", "onlus", "ets"}


def scarica(url):
    req = urllib.request.Request(url, headers={"User-Agent": "aggiorna-sito-associazioni"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def slug(s, maxlen=70):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:maxlen].rstrip("-") or "senza-titolo"


def sigla(nome):
    sigle = re.findall(r"\b[A-Z]{2,5}\b", nome)
    if sigle:
        return sigle[0][:4]
    parole = [p for p in re.split(r"[\s\-\"'()«»]+", nome) if p and p.lower() not in PAROLE_VUOTE]
    return "".join(p[0].upper() for p in parole)[:3] or nome[:2].upper()


def data_estesa(iso):
    d = date.fromisoformat(iso)
    g = "1°" if d.day == 1 else str(d.day)
    return f"{GIORNI[d.weekday()]} {g} {MESI[d.month - 1]} {d.year}"


def quando(n):
    if not n.get("data_evento"):
        return ""
    testo = data_estesa(n["data_evento"])
    if n.get("data_chiusura") and n["data_chiusura"] != n["data_evento"]:
        testo = f"da {testo} a {data_estesa(n['data_chiusura'])}"
    if n.get("orario"):
        testo += f", {n['orario']}"
    return testo[0].upper() + testo[1:]


def salva_foto(id_foto, codice):
    """Scarica la foto solo se non c'è già, ridotta a 1200 px di larghezza."""
    dest = FOTO / f"{codice}.jpg"
    if dest.exists():
        return dest
    try:
        from PIL import Image
        dati = scarica(f"{FEED}?foto={id_foto}")
        if "dati" not in dati:
            return None
        img = Image.open(io.BytesIO(base64.b64decode(dati["dati"])))
        img = img.convert("RGB")
        if img.width > 1200:
            img = img.resize((1200, round(img.height * 1200 / img.width)), Image.LANCZOS)
        FOTO.mkdir(parents=True, exist_ok=True)
        img.save(dest, "JPEG", quality=78, optimize=True, progressive=True)
        return dest
    except Exception as err:  # una foto che non si scarica non deve bloccare la pubblicazione
        print(f"Foto {id_foto} non scaricata: {err}", file=sys.stderr)
        return None


def main():
    if not FEED:
        sys.exit("Manca FEED_URL")
    feed = scarica(f"{FEED}?feed=1")

    associazioni, per_nome = [], {}
    for a in feed.get("associazioni", []):
        s = slug(a["nome"], 60)
        voce = {"slug": s, "nome": a["nome"], "sigla": sigla(a["nome"]),
                "contatti": {"sede": a.get("indirizzo", "")}}
        associazioni.append(voce)
        per_nome[a["nome"].strip().lower()] = s
    (DATI / "associazioni.json").write_text(json.dumps(associazioni, ensure_ascii=False, indent=2), encoding="utf-8")

    cartella = DATI / "notizie"
    cartella.mkdir(parents=True, exist_ok=True)
    for vecchio in cartella.glob("*.json"):
        vecchio.unlink()
    foto_usate = set()
    for n in feed.get("notizie", []):
        s_ass = per_nome.get(n["associazione"].strip().lower())
        if not s_ass or not n.get("titolo"):
            continue
        uscita = {
            "associazione": s_ass,
            "data": n["pubblicata"],
            "slug": slug(n["titolo"]),
            "codice": n["codice"],
            "titolo": n["titolo"].strip(),
            "sommario": n.get("sommario", "").strip(),
            "testo": [p.strip() for p in re.split(r"\n+", n.get("testo", "")) if p.strip()],
        }
        if n.get("data_evento"):
            uscita["evento"] = {"quando": quando(n), "dove": n.get("luogo", "").strip()}
            uscita["fine_evento"] = n.get("data_chiusura") or n["data_evento"]
        if n.get("email_info"):
            uscita["contatto"] = n["email_info"].strip()
        if n.get("foto"):
            f = salva_foto(n["foto"], n["codice"])
            if f:
                foto_usate.add(f.name)
                uscita["immagine"] = {"file": f"img/notizie/{f.name}",
                                      "alt": n.get("didascalia", "").strip() or uscita["titolo"],
                                      "didascalia": n.get("didascalia", "").strip()}
        nome_file = f'{uscita["data"]}-{uscita["slug"]}-{n["codice"][:6]}.json'
        (cartella / nome_file).write_text(json.dumps(uscita, ensure_ascii=False, indent=2), encoding="utf-8")

    if FOTO.exists():  # toglie le foto di notizie ritirate
        for f in FOTO.glob("*.jpg"):
            if f.name not in foto_usate:
                f.unlink()
    print(f"Feed: {len(associazioni)} associazioni, {len(list(cartella.glob('*.json')))} notizie.")


if __name__ == "__main__":
    main()
