"""Comprueba jornadas.json antes de subirlo. Uso: python3 validar.py"""
import json, re, sys
from datetime import datetime
err = []
J = json.load(open("jornadas.json", encoding="utf-8"))["jornadas"]
if len({d["j"] for d in J}) != len(J): err.append("jornada repetida")
for d in J:
    n = f"J{d['j']}"
    try: assert datetime.fromisoformat(d["close"]).tzinfo
    except Exception: err.append(n + ": cierre sin fecha y desfase válidos")
    if len(d["m"]) != 14: err.append(n + ": no hay 14 partidos")
    if not re.fullmatch(r"([1X2]{14})?", d["res"]): err.append(n + ": res debe estar vacío o tener 14 signos")
    for m in d["m"]:
        t = f"{n} {m['a']}-{m['b']}"
        for k in "clp":
            if len(m[k]) != 3 or sum(m[k]) != 100: err.append(f"{t}: {k} no suma 100")
        if any(abs(x - y) > 6 for x, y in zip(m["p"], m["c"])): err.append(t + ": p se aleja más de 6 puntos de c")
        if m["h"] and m["h"][0] != sum(m["h"][1:]): err.append(t + ": historial incoherente")
        if not all(re.fullmatch("[VED]{6}", m[k]) for k in ("fa", "fb")): err.append(t + ": forma no tiene 6 letras")
    p = d["pl"]
    if p["sa"] not in list("012M") or p["sb"] not in list("012M"): err.append(n + ": pleno no válido")
    if re.search(r'[<>]', json.dumps(d, ensure_ascii=False)): err.append(n + ": hay < o > en los textos")
print("\n".join(err) or f"Correcto: jornadas {[d['j'] for d in J]}")
sys.exit(bool(err))
