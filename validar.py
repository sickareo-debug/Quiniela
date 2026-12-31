"""Comprueba jornadas.json antes de subirlo. Uso: python3 validar.py"""
import json, os, re, sys
from datetime import datetime
from modelo import temporada
err = []
D = json.load(open("jornadas.json", encoding="utf-8")); J = D["jornadas"]
if os.path.getsize("jornadas.json") > 600000: err.append("archivo demasiado grande: ejecuta python3 modelo.py archivar")
if len({(temporada(d), d["j"]) for d in J}) != len(J): err.append("jornada repetida")
for d in J:
    n = f"J{d['j']}"
    try: assert datetime.fromisoformat(d["close"]).tzinfo
    except Exception: err.append(n + ": cierre sin fecha y desfase válidos")
    if len(d["m"]) != 14: err.append(n + ": no hay 14 partidos")
    if not re.fullmatch(r"([1X2]{14})?", d["res"]): err.append(n + ": res debe estar vacío o tener 14 signos")
    for m in d["m"]:
        t = f"{n} {m['a']}-{m['b']}"
        if not isinstance(m["k"], str) or not re.search(r"\d{1,2}:\d\d", m["k"]): err.append(t + ": falta el día y la hora (k)")
        for k in "clp":
            if len(m[k]) != 3 or sum(m[k]) != 100: err.append(f"{t}: {k} no suma 100")
        if any(abs(x - y) > 6 for x, y in zip(m["p"], m["c"])): err.append(t + ": p se aleja más de 6 puntos de c")
        if m["h"] and m["h"][0] != sum(m["h"][1:]): err.append(t + ": historial incoherente")
        f = m.get("f")
        if f:
            for k, n in (("casa", 4), ("fuera", 4), ("xg", 4), ("desc", 2)):
                if f.get(k) is not None and (len(f[k]) != n or not all(isinstance(x, (int, float)) and x >= 0 for x in f[k])): err.append(f"{t}: f.{k} no válido")
            for k in ("casa", "fuera"):
                if f.get(k) and f[k][1] > 3 * f[k][0]: err.append(f"{t}: f.{k} tiene más puntos de los posibles")
            for b in (f.get("bl") or []) + (f.get("bv") or []):
                if not (0 <= b["min"] <= 100 and 0 <= b["gol"] <= 100 and 0 <= b.get("pr", 1) <= 1): err.append(f"{t}: baja no válida ({b.get('n')})")
            if not -1 <= (f.get("mot") or 0) <= 1: err.append(t + ": motivación fuera de rango")
        if not all(re.fullmatch("[VED]{0,6}", m[k]) for k in ("fa", "fb")): err.append(t + ": forma no válida")
    p = d["pl"]
    if p["sa"] not in list("012M") or p["sb"] not in list("012M"): err.append(n + ": pleno no válido")
    if re.search(r'[<>]', json.dumps(d, ensure_ascii=False)): err.append(n + ": hay < o > en los textos")
print("\n".join(err) or f"Correcto: jornadas {[d['j'] for d in J]}")
sys.exit(bool(err))
