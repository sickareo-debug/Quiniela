"""Calcula nuestra probabilidad (p) de cada partido de la jornada abierta a partir de las casas (c) y de las estadísticas (f).

Uso:  python3 modelo.py calcular   -> rellena p en las jornadas sin resultado y sin cerrar que tengan f
      python3 modelo.py archivar   -> guarda en historico/ las jornadas cerradas viejas, para que la app descargue poco
      python3 modelo.py evaluar    -> compara nuestros pronósticos con los de las casas y el público en las jornadas cerradas

Idea: las cuotas ya recogen casi todo lo conocido, así que las estadísticas solo las corrigen un poco.
Los pesos son un punto de partida razonado, no están ajustados con datos históricos. La fuerza total de la corrección (K)
sí se aprende: cuando hay 5 jornadas cerradas con f, se elige la que mejor habría funcionado, y puede llegar a 0.

REGLA DEL USUARIO: solo cuenta lo actual. Usa únicamente datos de la temporada en curso y de los jugadores que están hoy en cada
plantilla. Al empezar una temporada todo se renueva: equipos, plantillas, clasificación y estadísticas parten de cero, y mientras un
equipo lleve menos de 4 partidos sus campos casa, fuera, bl y bv se dejan en null (manda la casa de apuestas). El historial de años anteriores (h) no entra en el cálculo, la app no lo enseña y no se debe citar en los textos w, i ni q.

Campos de f (todos admiten null si no hay dato; nunca se inventan):
  casa, fuera   [partidos, puntos, goles a favor, goles en contra] del local EN CASA y del visitante FUERA, esta liga
  xg            [xG a favor local, xG en contra local, xG a favor visitante, xG en contra visitante] por partido, últimos 5
  desc          [días de descanso local, días de descanso visitante] desde su último partido oficial
  bl, bv        bajas del local y del visitante: [{"n": nombre, "min": % de minutos jugados (0-100),
                "gol": % de los goles y asistencias de su equipo (0-100), "por": true si es el portero titular, "pr": probabilidad de no jugar (0-1)}]
  mot           motivación de -1 (mucho más el visitante) a 1 (mucho más el local); 0 si es pareja
"""
import json, math, os, sys
from datetime import datetime, timezone

F, DIR, ULTIMAS, MEMORIA = "jornadas.json", "historico", 6, 60
PESO = {"campo": .05, "goles": .05, "xg": .05, "forma": .03, "descanso": .015, "bajas": .30, "motivacion": .04}
TOPE_DELTA, TOPE_PUNTOS, MIN_JORNADAS = .22, 6, 5
lim = lambda x, a: max(-a, min(a, x))


def temporada(d):
    """De julio a junio, según la fecha de cierre: 2026-08 y 2027-05 son 2026/27. No hay que escribirla ni cambiarla a mano."""
    y, m = int(d["close"][:4]), int(d["close"][5:7])
    a = y if m >= 7 else y - 1
    return f"{a}/{(a + 1) % 100:02d}"


def archivo():
    """Todas las jornadas archivadas, de cualquier temporada."""
    if not os.path.isdir(DIR): return []
    return [d for n in sorted(os.listdir(DIR)) if n.endswith(".json") for d in json.load(open(os.path.join(DIR, n), encoding="utf-8"))["jornadas"]]


def aciertos(d, k): return sum(m[k].index(max(m[k])) == "1X2".index(d["res"][i]) for i, m in enumerate(d["m"]))


def baja(l):
    """Pérdida del equipo: 0 = nadie importante. Un titular fijo sin goles pesa 0,10; con el 30% de los goles, 0,40; un portero, 0,25."""
    t = sum((b.get("pr", 1)) * (b["min"] / 100 * (.25 if b.get("por") else .10) + b["gol"] / 100) for b in l)
    return min(t, .9)


def factores(m):
    """Cada factor en positivo favorece al local y en negativo al visitante."""
    f, r = m.get("f") or {}, {}
    ca, fu = f.get("casa"), f.get("fuera")
    if ca and fu and min(ca[0], fu[0]) >= 4:
        r["campo"] = PESO["campo"] * lim((ca[1] / ca[0] - 1.6) - (fu[1] / fu[0] - 1.1), 1.5)      # medias habituales en casa y fuera
        r["goles"] = PESO["goles"] * lim(((ca[2] - ca[3]) / ca[0] - .3) - ((fu[2] - fu[3]) / fu[0] + .3), 1.5)
    x = f.get("xg")
    if x: r["xg"] = PESO["xg"] * lim((x[0] - x[1]) - (x[2] - x[3]), 1.5)
    pt = lambda s: sum({"V": 3, "E": 1, "D": 0}[c] * (1 + i / 5) for i, c in enumerate(s)) / sum(1 + i / 5 for i in range(len(s)))  # lo reciente pesa el doble
    if min(len(m["fa"]), len(m["fb"])) >= 3: r["forma"] = PESO["forma"] * lim(pt(m["fa"]) - pt(m["fb"]), 2)
    d = f.get("desc")
    if d: r["descanso"] = PESO["descanso"] * (min(d[0], 7) - min(d[1], 7))                             # más de 7 días ya no ayuda
    if f.get("bl") is not None and f.get("bv") is not None: r["bajas"] = PESO["bajas"] * (baja(f["bv"]) - baja(f["bl"]))
    if f.get("mot"): r["motivacion"] = PESO["motivacion"] * lim(f["mot"], 1)
    return r


def mover(c, delta, k):
    """Aplica la corrección sin que ningún signo se aleje más de 6 puntos de las casas. Devuelve enteros que suman 100."""
    d = lim(delta * k, TOPE_DELTA)
    while True:
        q = [c[0] * math.exp(d), c[1], c[2] * math.exp(-d)]
        q = [100 * x / sum(q) for x in q]
        if max(abs(a - b) for a, b in zip(q, c)) <= TOPE_PUNTOS - .5 or abs(d) < 1e-3: break
        d *= .95
    e = [math.floor(x) for x in q]
    for i in sorted(range(3), key=lambda i: e[i] - q[i])[:100 - sum(e)]: e[i] += 1
    return e, q


def perdida(q, r): return -math.log(max(q["1X2".index(r)], .5) / 100)


def fuerza(J):
    """K entre 0 y 1,5 con menor error en las jornadas cerradas con f; con pocas, 1. Se mezcla con 1 para no sobreajustar."""
    J = sorted((d for d in J if d["res"]), key=lambda d: d["close"])[-MEMORIA:]                          # como mucho, el último año
    P = [(m["c"], sum(factores(m).values()), d["res"][i]) for d in J if d["res"] for i, m in enumerate(d["m"]) if m.get("f")]
    n = sum(1 for d in J if d["res"] and any(m.get("f") for m in d["m"]))
    if n < MIN_JORNADAS: return 1.0, n
    K = min((k / 10 for k in range(16)), key=lambda k: sum(perdida(mover(c, dl, k)[1], r) for c, dl, r in P))
    w = n / (n + 10)
    return round(w * K + (1 - w), 2), n


def main():
    D = json.load(open(F, encoding="utf-8")); J = D["jornadas"]
    if sys.argv[1:] == ["calcular"]:
        k, n = fuerza(archivo() + J); print(f"Fuerza de la corrección: {k} (jornadas cerradas con estadísticas: {n})")
        for d in J:
            if d["res"] or datetime.fromisoformat(d["close"]) < datetime.now(timezone.utc): continue
            for m in d["m"]:
                if not m.get("f"): print(f"  J{d['j']} {m['a']}-{m['b']}: sin f, se deja igual"); continue
                r = factores(m); m["p"], _ = mover(m["c"], sum(r.values()), k); m["fac"] = {a: round(b, 3) for a, b in r.items()}; m["fk"] = k
                print(f"  J{d['j']} {m['a']}-{m['b']}: casas {m['c']} -> nuestra {m['p']}  {m['fac']}")
        json.dump(D, open(F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    elif sys.argv[1:] == ["archivar"]:
        viejas = sorted((d for d in J if d["res"]), key=lambda d: d["close"])[:-ULTIMAS]
        for d in viejas:
            t = temporada(d); os.makedirs(DIR, exist_ok=True); n = os.path.join(DIR, t.replace("/", "-") + ".json")
            A = json.load(open(n, encoding="utf-8")) if os.path.exists(n) else {"jornadas": []}
            A["jornadas"] = sorted([x for x in A["jornadas"] if x["j"] != d["j"]] + [d], key=lambda x: x["close"])
            json.dump(A, open(n, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            R = [x for x in D.get("resumen", []) if (x["t"], x["j"]) != (t, d["j"])]
            D["resumen"] = R + [{"t": t, "j": d["j"], **{k: aciertos(d, k) for k in "pcl"}}]
        D["jornadas"] = [d for d in J if d not in viejas]
        json.dump(D, open(F, "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(f"Archivadas {len(viejas)}; quedan {len(D['jornadas'])}")
    elif sys.argv[1:] == ["evaluar"]:
        J = archivo() + J
        T = {"p": [0, 0], "c": [0, 0], "l": [0, 0]}; N = 0
        for d in J:
            for i, m in enumerate(d["m"]) if d["res"] else []:
                N += 1
                for a in T: T[a][0] += perdida(m[a], d["res"][i]); T[a][1] += m[a].index(max(m[a])) == "1X2".index(d["res"][i])
        if not N: print("Aún no hay jornadas cerradas"); return
        for a, t in (("p", "Nuestra"), ("c", "Casas"), ("l", "Público")): print(f"{t}: {T[a][1]} de {N} aciertos, error {T[a][0] / N:.4f} (menos es mejor)")
        if N < 140: print(f"Con {N} partidos la diferencia puede ser azar; hacen falta cientos para fiarse.")
    else: sys.exit(__doc__)


if __name__ == "__main__": main()
